from collections.abc import Callable

from android.app import Activity
from android.graphics import Color
from android.os import Bundle
from com.github.mikephil.charting.charts import LineChart
from com.github.mikephil.charting.data import LineData, LineDataSet

from .curves import fading_wave, points, wave


class MainActivity(Activity):
    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)

        chart = LineChart(self)
        chart.getDescription().setEnabled(False)
        data = LineData()
        data.addDataSet(self.line("sin x", wave, Color.BLUE))
        data.addDataSet(self.line("fading sin x", fading_wave, Color.RED))
        chart.setData(data)
        chart.animateX(1000)
        self.setContentView(chart)

    def line(
        self, label: str, curve: Callable[[float], float], color: int
    ) -> LineDataSet:
        line = LineDataSet(list(points(curve)), label)
        line.setColor(color)
        line.setLineWidth(2)
        line.setDrawCircles(False)
        line.setDrawValues(False)
        return line
