"""Client-relative coordinates and resolution profiles."""

from yorha.Errors import TargetError
from yorha.windows.Window import WinGetClientPos


# Named screen height constants - use these as dict keys everywhere instead of magic numbers.
class Resolution:
    FHD = 1080
    WUXGA = 1200
    QHD = 1440
    WQXGA = 1600
    UHD = 2160


# Position of a UI element relative to the screen width.
# Left-anchored elements sit at X=0 regardless of screen width.
# Center/Right-anchored elements shift when the screen is wider than the reference.
class Position:
    L = 1   # Left     - no offset
    C = 2   # Center   - half the width delta
    R = 3   # Right    - full width delta
    F = 4   # Fullscreen - no conversion, coords are already screen-relative


# Aspect ratio identifiers - string tags, not pixel widths.
class AspectRatio:
    W = "16:9"    # 1920@1080, 2560@1440, 3840@2160
    U = "21:9"    # 2560@1080, 3440@1440


_16_10_LOOKUP = {1200: [Resolution.FHD, 60], 1600: [Resolution.QHD, 80]}


# Maps a 16:10 height to its 16:9 base height and the Y offset to apply.
# Returns [baseHeight, yOffset]. For non-16:10 heights returns [height, 0].
def _16_10BaseHeight(height) -> list[int]:
    return _16_10_LOOKUP.get(height, [height, 0])


# Heights the games define no entries for: the UI is the base height's, scaled up. 3840x2160 is exactly
# 2560x1440 x1.5, so a QHD entry is translated to 16:9 in QHD space and then multiplied.
_SCALED_LOOKUP = {Resolution.UHD: [Resolution.QHD, 1.5]}


# Returns [baseHeight, scale]. For heights that have their own entries returns [height, 1].
def _ScaledBaseHeight(height) -> list:
    return _SCALED_LOOKUP.get(height, [height, 1])


# The base height whose entries and profiles apply to a screen height, past the 16:10 and the scaled mapping.
def _EntryHeight(height) -> int:
    return _ScaledBaseHeight(_16_10BaseHeight(height)[0])[0]


# A value recorded at the base height (a number or a list of numbers) at the current screen's scale.
def ScaleToScreen(value, scale):
    if scale == 1:
        return value
    if isinstance(value, (list, tuple)):
        return [round(item * scale) for item in value]
    return round(value * scale)


# Returns 0 if y is in the top HUD bar (anchored, no nudge), 1 otherwise (full nudge).
def _YZone(y, baseHeight) -> int:
    threshold = (150 * baseHeight) / Resolution.FHD
    return 0 if (y < threshold) else 1


def ClientSize():
    try:
        return WinGetClientPos("A")[2:]
    except TargetError:
        return (0, 0)


def Translate(x, y, alignment, source, offset, wide, centerOffset, rightOffset):
    if (alignment == Position.F) or ((source == AspectRatio.U) == wide):
        return [x, y]
    shift = offset.GetBase() if hasattr(offset, "GetBase") else offset
    if alignment == Position.C:
        shift += centerOffset
    elif alignment == Position.R:
        shift += rightOffset
    return [x + shift if wide else x - shift, y]


# AR translation offsets for one height + aspect ratio combination.
# centerOffset - X pixels to add/subtract for Position.C elements
# rightOffset  - X pixels to add/subtract for Position.R elements
class ResProfile:
    def __init__(self, centerOffset: int, rightOffset: int) -> None:
        self.centerOffset = centerOffset
        self.rightOffset = rightOffset


# Lookup table of AR offsets keyed by "height_AR".
# 16:9 profiles are omitted - no offset needed (centerOffset = rightOffset = 0).
# 16:10 and scaled (4K) heights resolve to their base via _EntryHeight() before lookup.
_profiles = {
    f"{Resolution.FHD}_U": ResProfile(320, 640),
    f"{Resolution.QHD}_U": ResProfile(440, 880),
}


def UltrawideProfile(height):
    key = f"{_EntryHeight(height)}_U"
    if key not in _profiles:
        raise RuntimeError(f"No ultrawide profile for height {height}")
    return _profiles[key]


def ConvertAspectRatio(x, y, alignment, source, offset):
    if alignment == Position.F:
        return [x, y]
    width, height = ClientSize()
    base, scale = _ScaledBaseHeight(height)
    wide = width >= (1.9 * height)
    if (source == AspectRatio.U) == wide:
        return ScaleToScreen([x, y], scale)
    profile = UltrawideProfile(base)
    return ScaleToScreen(Translate(x, y, alignment, source, offset, wide,
                                   profile.centerOffset, profile.rightOffset), scale)
