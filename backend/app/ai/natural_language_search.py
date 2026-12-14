
"""
Keyword-based natural-language accommodation search parser.

The parser converts an ordinary English query into structured filters.
The backend always re-validates every filter against real records
before querying availability.
"""

from dataclasses import dataclass
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.llm_client import call_llm_json
from app.models.building import Building


class NaturalLanguageSearchError(ValueError):
    """Raised when a query cannot be resolved into valid filters."""


NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


@dataclass
class ParsedSearchQuery:
    quantity: int | None = None
    gender: str | None = None
    building_reference: str | None = None
    floor_number: int | None = None
    room_type: str | None = None
    same_team: bool = True


def parse_search_query(query: str) -> ParsedSearchQuery:
    if not query or not query.strip():
        raise NaturalLanguageSearchError(
            "The search query cannot be empty."
        )

    normalized = re.sub(
        r"\s+",
        " ",
        query.strip().lower(),
    )

    tokens = normalized.split(" ")

    parsed = ParsedSearchQuery()

    for index, token in enumerate(tokens):
        clean_token = token.strip(".,?!")
        if clean_token in NUMBER_WORDS:
            parsed.quantity = NUMBER_WORDS[clean_token]
            continue

        if clean_token.isdigit() and 1 <= int(clean_token) <= 50:
            parsed.quantity = int(clean_token)
            continue

        if clean_token in ("male", "men", "mens", "man", "guys", "boys"):
            parsed.gender = "male"
            continue

        if clean_token in ("female", "women", "womens", "woman", "girls"):
            parsed.gender = "female"
            continue

        if clean_token in ("single", "double", "shared"):
            parsed.room_type = clean_token
            continue

        if clean_token in ("building", "block", "tower"):
            following = (
                tokens[index + 1].strip(".,?!") if index + 1 < len(tokens) else ""
            )
            if clean_token == "block" and following and len(following) == 1 and following.isalpha():
                parsed.building_reference = f"block {following}"
            elif following and not following.isdigit():
                parsed.building_reference = following

    floor_match = re.search(r"floor\s+(\d+)", normalized)

    if floor_match:
        parsed.floor_number = int(floor_match.group(1))

    return parsed


def parse_search_query_with_ai(
    query: str,
    available_buildings: list[tuple[str, str]] | None = None,
) -> tuple[ParsedSearchQuery, str, str | None]:
    """
    Use configured LLM to extract structured filters from natural language,
    falling back gracefully to parse_search_query when unavailable or invalid.
    """
    if not query or not query.strip():
        raise NaturalLanguageSearchError("The search query cannot be empty.")

    building_hint = ", ".join(
        f"{code} ({name})" for code, name in (available_buildings or [])
    ) or "none listed"

    system_prompt = (
        "You extract accommodation search filters from user queries. "
        "Return ONLY a JSON object with keys: "
        '"quantity" (int 1-50 or null), '
        '"gender" ("male" | "female" | null), '
        '"building_reference" (string code/name mentioned or null), '
        '"floor_number" (int >= 0 or null), '
        '"room_type" ("single" | "double" | "shared" | null), '
        '"same_team" (boolean, true if grouping in same room is desired). '
        "Never invent a building_reference that was not requested by the user."
    )
    user_prompt = f"Active buildings: {building_hint}\nQuery: {query.strip()}"

    llm_data, model_used, ai_mode = call_llm_json(system_prompt, user_prompt)
    if llm_data is None:
        return parse_search_query(query), ai_mode, model_used

    parsed = ParsedSearchQuery()
    raw_qty = llm_data.get("quantity")
    if isinstance(raw_qty, int) and not isinstance(raw_qty, bool) and 1 <= raw_qty <= 50:
        parsed.quantity = raw_qty

    raw_gender = str(llm_data.get("gender") or "").strip().lower()
    if raw_gender in ("male", "female"):
        parsed.gender = raw_gender

    raw_bldg = llm_data.get("building_reference")
    if isinstance(raw_bldg, str) and raw_bldg.strip():
        parsed.building_reference = raw_bldg.strip()

    raw_floor = llm_data.get("floor_number")
    if isinstance(raw_floor, int) and not isinstance(raw_floor, bool) and 0 <= raw_floor <= 100:
        parsed.floor_number = raw_floor

    raw_rtype = str(llm_data.get("room_type") or "").strip().lower()
    if raw_rtype in ("single", "double", "shared"):
        parsed.room_type = raw_rtype

    if isinstance(llm_data.get("same_team"), bool):
        parsed.same_team = llm_data["same_team"]

    return parsed, "llm", model_used


def resolve_building_reference(
    db: Session,
    reference: str | None,
) -> object | None:
    """
    Resolve a building reference token to a Building row.

    Raises NaturalLanguageSearchError when a reference was mentioned
    but no matching building exists, so invalid filters are rejected
    instead of silently ignored.
    """

    if not reference:
        return None

    clean_ref = reference.strip().lower()

    building = db.scalar(
        select(Building).where(
            func.lower(Building.code) == clean_ref
        )
    )

    if building is None:
        building = db.scalar(
            select(Building).where(
                func.lower(Building.name) == clean_ref
            )
        )

    if building is None:
        building = db.scalar(
            select(Building).where(
                func.lower(Building.code).like(f"%{clean_ref}%")
            )
        )

    if building is None:
        building = db.scalar(
            select(Building).where(
                func.lower(Building.name).like(
                    f"%{clean_ref}%"
                )
            )
        )

    if building is None:
        raise NaturalLanguageSearchError(
            f"No building matches '{reference}'."
        )

    return building
