"""Diet and allergen rules. Pure functions: no I/O, no LLM."""
from dataclasses import dataclass

from app.core.errors import DomainError

TAGGED = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
ALIASES = {
    "peanuts": {"peanut"}, "groundnut": {"peanut"}, "groundnuts": {"peanut"},
    "nut": {"peanut", "tree_nut"}, "nuts": {"peanut", "tree_nut"},
    "tree nut": {"tree_nut"}, "tree nuts": {"tree_nut"}, "treenut": {"tree_nut"},
    "milk": {"dairy"}, "lactose": {"dairy"}, "wheat": {"gluten"},
    "soya": {"soy"}, "soybean": {"soy"}, "eggs": {"egg"},
    "prawn": {"shellfish"}, "prawns": {"shellfish"}, "crab": {"shellfish"},
}
# Allergens the dataset does not tag: fall back to matching dish names.
NAME_HINTS = {"fish": ("fish", "surmai", "pomfret", "rohu", "tuna", "salmon")}

_VEG_TYPES = {
    "jain": {"veg"},
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


def normalize_allergens(raw: list[str]) -> set[str]:
    out: set[str] = set()
    for item in raw:
        key = item.strip().lower().replace("-", " ")
        if not key:
            continue
        out |= ALIASES.get(key, {key.replace(" ", "_") if key.replace(" ", "_") in TAGGED else key})
    return out


@dataclass(frozen=True)
class Constraints:
    diets: frozenset[str]
    allergens: frozenset[str]

    @classmethod
    def build(cls, diet: str, allergens: list[str], extra_diet: str | None = None,
              extra_allergens: list[str] | None = None) -> "Constraints":
        """Session constraints can only tighten the profile, never loosen it."""
        diets = {diet} | ({extra_diet} if extra_diet else set())
        merged = normalize_allergens(list(allergens) + list(extra_allergens or []))
        return cls(frozenset(diets), frozenset(merged))

    @property
    def strictest_diet(self) -> str:
        return next(d for d in ("jain", "veg", "eggetarian", "nonveg") if d in self.diets)

    def violations(self, dish: dict) -> list[str]:
        problems = []
        if any(dish["veg_type"] not in _VEG_TYPES[d] for d in self.diets):
            problems.append(f"not suitable for a {self.strictest_diet} diet")
        if "jain" in self.diets and not dish["jain_friendly"]:
            problems.append("not Jain-friendly")
        present = set(dish["allergens"]) | ({"egg"} if dish["veg_type"] == "egg" else set())
        name = dish["name"].lower()
        for allergen in sorted(self.allergens):
            if allergen in present:
                problems.append(f"contains {allergen}")
            elif allergen not in TAGGED and any(h in name for h in NAME_HINTS.get(allergen, (allergen,))):
                problems.append(f"name suggests {allergen}")
        return problems

    def allows(self, dish: dict) -> bool:
        return not self.violations(dish)

    def require(self, dish: dict) -> None:
        if problems := self.violations(dish):
            raise DomainError("UNSAFE_DISH", f"{dish['name']}: {', '.join(problems)}.", dish_id=dish["_id"])
