"""Goods-to-vehicle fit engine (ADR-016, DOC-15 §6.1, FR-SYS-16).

One deterministic function with no I/O, used with **category limits** at quote time and with
the **driver's registered vehicle** at offer and assignment time. Rules F1-F7 each return a
stable reason code; a category or vehicle is suitable only if every rule passes.
"""

import enum
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

# DOC-15 §6.1 placeholder (`fit.volume_fill_factor`): F5 is a conservative heuristic, not
# three-dimensional packing. The live value is a versioned setting passed in by the caller.
DEFAULT_FILL_FACTOR = Decimal("0.6")


class Reason(enum.StrEnum):
    CATEGORY_NOT_ALLOWED = "CATEGORY_NOT_ALLOWED"  # F1, never overridable
    WEIGHT_EXCEEDED = "WEIGHT_EXCEEDED"  # F2
    ITEM_TOO_HEAVY = "ITEM_TOO_HEAVY"  # F3
    ITEM_TOO_LARGE = "ITEM_TOO_LARGE"  # F4
    VOLUME_EXCEEDED = "VOLUME_EXCEEDED"  # F5
    TOO_MANY_PIECES = "TOO_MANY_PIECES"  # F6
    HANDLING_NOT_SUPPORTED = "HANDLING_NOT_SUPPORTED"  # F7


class Handling(enum.StrEnum):
    FRAGILE = "FRAGILE"
    KEEP_UPRIGHT = "KEEP_UPRIGHT"
    KEEP_DRY = "KEEP_DRY"
    TWO_PERSON_LIFT = "TWO_PERSON_LIFT"


@dataclass(frozen=True)
class Item:
    """One item line: ``quantity`` identical pieces. Dimensions are the entered values or the
    size preset; the caller resolves presets before calling."""

    cargo_category: str
    quantity: int
    weight_g: int  # per piece
    length_cm: int
    width_cm: int
    height_cm: int
    handling: frozenset[Handling] = frozenset()

    def __post_init__(self) -> None:
        if self.quantity < 1 or self.weight_g < 0:
            raise ValueError("quantity must be >= 1 and weight >= 0")
        if min(self.length_cm, self.width_cm, self.height_cm) < 1:
            raise ValueError("dimensions must be >= 1 cm")

    @property
    def volume_cm3(self) -> int:
        return self.length_cm * self.width_cm * self.height_cm


@dataclass(frozen=True)
class Capacity:
    """Limits of a vehicle category, or of one registered vehicle (its measured cargo space,
    capacity and weather protection, with the category's other limits)."""

    allowed_cargo: frozenset[str]  # F1: the fit matrix row of the vehicle category
    max_weight_kg: int
    length_cm: int
    width_cm: int
    height_cm: int
    volume_m3: Decimal
    weather_protected: bool
    max_single_item_weight_kg: int | None = None
    max_load_height_cm: int | None = None  # open beds: the safe load height replaces the height
    max_pieces: int | None = None

    @property
    def usable_height_cm(self) -> int:
        return self.max_load_height_cm if self.max_load_height_cm is not None else self.height_cm


@dataclass(frozen=True)
class LoadingHelp:
    """F7 two-person lift: helpers booked, or the customer confirms two people load at both ends."""

    helpers: int = 0
    two_people_confirmed: bool = False


@dataclass(frozen=True)
class FitResult:
    reasons: tuple[Reason, ...] = field(default_factory=tuple)

    @property
    def ok(self) -> bool:
        return not self.reasons


def _fits(item: Item, cap: Capacity) -> bool:
    """F4: rotation allowed unless the item must stay upright."""
    height = cap.usable_height_cm
    if Handling.KEEP_UPRIGHT in item.handling:
        if item.height_cm > height:
            return False
        footprint = sorted((item.length_cm, item.width_cm), reverse=True)
        floor = sorted((cap.length_cm, cap.width_cm), reverse=True)
        return all(i <= s for i, s in zip(footprint, floor, strict=True))
    dims = sorted((item.length_cm, item.width_cm, item.height_cm), reverse=True)
    space = sorted((cap.length_cm, cap.width_cm, height), reverse=True)
    return all(i <= s for i, s in zip(dims, space, strict=True))


def evaluate_fit(
    items: Sequence[Item],
    capacity: Capacity,
    help_: LoadingHelp = LoadingHelp(),
    fill_factor: Decimal = DEFAULT_FILL_FACTOR,
) -> FitResult:
    """Rules F1-F7. Every failing rule is reported once, in rule order."""
    if not items:
        raise ValueError("at least one item line is required")
    if not Decimal(0) < fill_factor <= Decimal(1):
        raise ValueError("fill factor must be in (0, 1]")
    reasons: list[Reason] = []

    def fail(reason: Reason, failed: bool) -> None:
        if failed:
            reasons.append(reason)

    flags: set[Handling] = set().union(*(i.handling for i in items))
    fail(
        Reason.CATEGORY_NOT_ALLOWED,
        any(i.cargo_category not in capacity.allowed_cargo for i in items),
    )
    total_g = sum(i.weight_g * i.quantity for i in items)
    fail(Reason.WEIGHT_EXCEEDED, total_g > capacity.max_weight_kg * 1000)
    heaviest_g = max(i.weight_g for i in items)
    single = capacity.max_single_item_weight_kg
    fail(Reason.ITEM_TOO_HEAVY, single is not None and heaviest_g > single * 1000)
    fail(Reason.ITEM_TOO_LARGE, not all(_fits(i, capacity) for i in items))
    volume_cm3 = sum(i.volume_cm3 * i.quantity for i in items)
    fail(Reason.VOLUME_EXCEEDED, Decimal(volume_cm3) > capacity.volume_m3 * 1_000_000 * fill_factor)
    pieces = sum(i.quantity for i in items)
    fail(Reason.TOO_MANY_PIECES, capacity.max_pieces is not None and pieces > capacity.max_pieces)
    dry_fails = Handling.KEEP_DRY in flags and not capacity.weather_protected
    lift_fails = (
        Handling.TWO_PERSON_LIFT in flags and help_.helpers < 1 and not help_.two_people_confirmed
    )
    fail(Reason.HANDLING_NOT_SUPPORTED, dry_fails or lift_fails)
    return FitResult(tuple(reasons))


def suitable(results: Iterable[tuple[str, FitResult]]) -> list[str]:
    """Codes of the categories or vehicles whose result passed, in the given order."""
    return [code for code, result in results if result.ok]
