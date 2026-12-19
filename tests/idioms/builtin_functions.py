import math


def main(args: list[str]) -> None:
    words = ["pear", "Fig", "apple"]
    print(sorted(words, key=len), sorted(words, key=str.lower))
    print(max(words, key=len), min(words, key=str.lower))
    words.sort(key=len, reverse=True)
    print(words)
    print(list(map(str, [1, 2])), ",".join(map(str, [3, 4])))
    print([n + 1 for n in map(int, "5 6".split())])
    print(sum(map(len, words)))
    print(math.pi > 3.14, round(math.tau / math.pi))
