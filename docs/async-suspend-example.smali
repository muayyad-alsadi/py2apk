# Example for "await gives its thread back". Written by hand.
# Assembled with the smali of apktool 3.0.3, and run on Android 35.
# Promise.then(r): true = r runs later on the pool. false = ready now.
#
# async def foo(ms: int) -> int:
#     a = await sleep(ms)      # sleep gives 1
#     b = await sleep(ms)
#     return a + b
.class public Ldemo/Foo;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.field private state:I                   # where to continue
.field private ms:I                      # locals that must survive
.field private a:I
.field private wait:Ldemo/Promise;       # what we wait for
.field public final result:Ldemo/Promise;

.method public constructor <init>(I)V
    .registers 3
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput p1, p0, Ldemo/Foo;->ms:I
    new-instance v0, Ldemo/Promise;
    invoke-direct {v0}, Ldemo/Promise;-><init>()V
    iput-object v0, p0, Ldemo/Foo;->result:Ldemo/Promise;
    return-void
.end method

.method public run()V
    .registers 5
    :try_start
    iget v0, p0, Ldemo/Foo;->state:I
    packed-switch v0, :resume_table      # jump to where we stopped

    # --- state 0: start, then "await sleep(ms)"
    iget v0, p0, Ldemo/Foo;->ms:I
    invoke-static {v0}, Ldemo/Rt;->sleep(I)Ldemo/Promise;
    move-result-object v1
    iput-object v1, p0, Ldemo/Foo;->wait:Ldemo/Promise;
    const/4 v0, 0x1
    iput v0, p0, Ldemo/Foo;->state:I
    invoke-virtual {v1, p0}, Ldemo/Promise;->then(Ljava/lang/Runnable;)Z
    move-result v0
    if-eqz v0, :resume_1                 # ready already: go on
    return-void                          # PAUSE: the thread is free

    # --- state 1: a = result, then "await sleep(ms)"
    :resume_1
    iget-object v1, p0, Ldemo/Foo;->wait:Ldemo/Promise;
    invoke-virtual {v1}, Ldemo/Promise;->value()Ljava/lang/Object;
    move-result-object v1
    check-cast v1, Ljava/lang/Integer;
    invoke-virtual {v1}, Ljava/lang/Integer;->intValue()I
    move-result v0
    iput v0, p0, Ldemo/Foo;->a:I         # save the local "a"
    iget v0, p0, Ldemo/Foo;->ms:I
    invoke-static {v0}, Ldemo/Rt;->sleep(I)Ldemo/Promise;
    move-result-object v1
    iput-object v1, p0, Ldemo/Foo;->wait:Ldemo/Promise;
    const/4 v0, 0x2
    iput v0, p0, Ldemo/Foo;->state:I
    invoke-virtual {v1, p0}, Ldemo/Promise;->then(Ljava/lang/Runnable;)Z
    move-result v0
    if-eqz v0, :resume_2
    return-void                          # PAUSE: the thread is free

    # --- state 2: b = result, then "return a + b"
    :resume_2
    iget-object v1, p0, Ldemo/Foo;->wait:Ldemo/Promise;
    invoke-virtual {v1}, Ldemo/Promise;->value()Ljava/lang/Object;
    move-result-object v1
    check-cast v1, Ljava/lang/Integer;
    invoke-virtual {v1}, Ljava/lang/Integer;->intValue()I
    move-result v0
    iget v2, p0, Ldemo/Foo;->a:I
    add-int/2addr v0, v2
    invoke-static {v0}, Ljava/lang/Integer;->valueOf(I)Ljava/lang/Integer;
    move-result-object v0
    iget-object v1, p0, Ldemo/Foo;->result:Ldemo/Promise;
    invoke-virtual {v1, v0}, Ldemo/Promise;->complete(Ljava/lang/Object;)V
    :try_end
    .catchall {:try_start .. :try_end} :failed
    return-void

    :failed
    move-exception v0
    iget-object v1, p0, Ldemo/Foo;->result:Ldemo/Promise;
    invoke-virtual {v1, v0}, Ldemo/Promise;->fail(Ljava/lang/Throwable;)V
    return-void

    :resume_table
    .packed-switch 0x1
        :resume_1
        :resume_2
    .end packed-switch
.end method
