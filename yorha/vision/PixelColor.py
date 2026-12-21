from __future__ import annotations

from yorha.scheduling.Threads import Checkpoint
from yorha.scheduling.Timing import TickCount
from yorha.vision.Geometry import AspectRatio, Position
from yorha.vision.PixelColorTarget import PixelColorTarget


class PixelColor(PixelColorTarget):

    def __init__(self, color, x, y, position=Position.F, ratio=AspectRatio.W, offset=0, name="") -> None:
        """Coordinates are converted lazily at call time.

        color    target pixel color (hex or decimal), e.g. 0xFF0000, "0xFF0000"
        x, y     position in source resolution
        position Position context used by ConvertAspectRatio (Position.L, Position.C, Position.R)
        ratio    source aspect ratio used by ConvertAspectRatio (AspectRatio.W, AspectRatio.U)
        offset   int|OffsetDef coordinate offset used by ConvertAspectRatio, resolved at call time
        """
        super().__init__(color, position, ratio, offset, name)
        self._x = x
        self._y = y

    def GetCoords(self):
        if hasattr(self, "_coordsOverride"):
            return self._coordsOverride
        return self.Convert(self._x, self._y, self._position, self._ratio, self._offset)

    def SetCoords(self, coords) -> None:
        self._coordsOverride = coords

    def Wait(self, timeout=50, variation=0, log=True) -> bool:
        """Waits until the pixel color is found or timeout is reached; true if found within it.
        variation: 0-255, the allowed number of shades of variation.
        On the macro thread every read is a stop point: a stop or pause applies here, not at the timeout."""
        Checkpoint()
        startTime = TickCount()
        variation = max(variation, self.ExtraVariation())
        color = self.color
        coords = self.GetCoords()
        name = getattr(self, "name", "")
        offset = 1

        if self.Snapshot.Covers(coords[0] - offset, coords[1] - offset, coords[0] + offset, coords[1] + offset):
            found = self.Snapshot.Search(coords[0] - offset, coords[1] - offset, coords[0] + offset, coords[1] + offset, color, variation) != ""
            if log:
                self.Trace(f"PixelColor.wait[{coords[0]},{coords[1]}] - {color} %{variation}. Snapshot: {'found' if found else 'not found'}. ({name})")
            return found
        while True:
            Checkpoint()
            try:
                ret = self.Snapshot.PixelSearch(coords[0] - offset, coords[1] - offset, coords[0] + offset, coords[1] + offset, color, variation)
            except OSError as e:
                if log:
                    self.Trace(f"PixelColor.wait: PixelSearch failed ({e}). Screen unavailable. ({name})")
                return False
            if ret:
                if log:
                    self.Trace(
                        f"PixelColor.wait[{coords[0]},{coords[1]}] - {color} %{variation}. TO: {timeout} ms. Found in: {TickCount() - startTime} ms. ({name})"
                    )
                return True
            elif (timeout > 0) and ((TickCount() - startTime) >= timeout):
                if log:
                    self.Trace(
                        f"PixelColor.wait[{coords[0]},{coords[1]}] - {color} %{variation}. TO: {timeout} ms. Timeout reached. ({name})"
                    )
                return False

    def ResolveClick(self, timeout=1, variation=0):
        return self.GetCoords()

    def Click(self, timeout, variation=0, delay=0):
        ret = self.Wait(timeout, variation)
        if ret:
            coords = self.GetCoords()
            self.ClickAt(coords, delay)
            return coords
        else:
            return False

    # -------- string --------
    def ToString(self) -> str:
        coords = self.GetCoords()
        return f'PixelColor{{name="{self.name}", color="{self.color}", coords=("{coords[0]},{coords[1]}")}}"'

    def __str__(self) -> str:
        return self.ToString()
