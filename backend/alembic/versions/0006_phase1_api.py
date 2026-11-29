"""Columns the Phase 1 API needs, and the 80 guideline entity types in the catalog.

- entity_types.nestable: wizard step 4 "Nested" checkbox (type may appear inside another span)
- entity_type_catalog.color: hex colour shown in the picker
- projects.language: wizard step 1 language
- projects.name unique: POST /projects returns 409 on a taken name
- projects.tokenizer default: oppaword (what the frontend sends)
- catalog seed: Burmese NER Guideline v4, entity list (L01-L80)
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# label groups and picker colours (numbers and amounts are grey, as in the guideline)
GROUP_COLORS: dict[str, str] = {
    "Person": "#60a5fa",
    "Administrative places": "#fbbf24",
    "Geographical places": "#34d399",
    "Addresses": "#fb923c",
    "Organisations": "#a78bfa",
    "Institutions, venues and media": "#e879f9",
    "Facilities": "#f472b6",
    "Identity and language": "#22d3ee",
    "Events": "#f87171",
    "Projects and initiatives": "#fb923c",
    "Creative works": "#e879f9",
    "Products": "#34d399",
    "Other named entities": "#a78bfa",
    "Temporal expressions": "#94a3b8",
    "Numerical expressions": "#94a3b8",
}

# (code, label, group) in guideline order, L01-L80
CATALOG: list[tuple[str, str, str]] = [
    ("PER", "Person", "Person"),
    ("TITLE", "Honorific or personal designation", "Person"),
    ("JOB", "Job or formal position", "Person"),
    ("COUNTRY", "Country", "Administrative places"),
    ("ADMIN_REGION", "Administrative region", "Administrative places"),
    ("STATE", "State", "Administrative places"),
    ("UNION_TERRITORY", "Union territory", "Administrative places"),
    ("SELF_ADMIN_AREA", "Self administered area", "Administrative places"),
    ("DISTRICT", "District", "Administrative places"),
    ("TOWNSHIP", "Township", "Administrative places"),
    ("WARD", "Ward", "Administrative places"),
    ("VILLAGE_TRACT", "Village tract", "Administrative places"),
    ("VILLAGE", "Village", "Administrative places"),
    ("URBAN_SETTLEMENT", "City or town", "Administrative places"),
    ("GPE_OTHER", "Other political or administrative place", "Administrative places"),
    ("GEO_REGION", "Geographical region", "Geographical places"),
    ("RIVER", "River", "Geographical places"),
    ("LAKE", "Lake or named inland water body", "Geographical places"),
    ("MOUNTAIN", "Mountain or mountain range", "Geographical places"),
    ("SEA", "Sea or ocean", "Geographical places"),
    ("FOREST", "Forest", "Geographical places"),
    ("CONTINENT", "Continent", "Geographical places"),
    ("ISLAND", "Island or archipelago", "Geographical places"),
    ("LOC_OTHER", "Other geographical place", "Geographical places"),
    ("ADDRESS", "Address", "Addresses"),
    ("ORG_GOVERNMENT", "Government organization", "Organisations"),
    ("ORG_POLITICAL", "Political organization", "Organisations"),
    ("ORG_ARMED", "Armed organization or unit", "Organisations"),
    ("ORG_RELIGIOUS", "Religious organization", "Organisations"),
    ("ORG_COMPANY", "Company", "Organisations"),
    ("ORG_NGO", "Nongovernmental nonprofit organization", "Organisations"),
    ("ORG_SPORTS_TEAM", "Sports team", "Organisations"),
    ("ORG_OTHER", "Other organization", "Organisations"),
    ("EDUCATIONAL_INSTITUTION", "Educational institution", "Institutions, venues and media"),
    ("HOSPITAL", "Hospital or named medical institution", "Institutions, venues and media"),
    ("HOTEL", "Hotel or named lodging establishment", "Institutions, venues and media"),
    ("MUSEUM", "Museum", "Institutions, venues and media"),
    ("MEDIA", "Media outlet or publication", "Institutions, venues and media"),
    ("FAC_AIRPORT", "Airport", "Facilities"),
    ("FAC_ROAD", "Road or named land route", "Facilities"),
    ("FAC_BRIDGE", "Bridge", "Facilities"),
    ("FAC_RELIGIOUS_SITE", "Religious site", "Facilities"),
    ("FAC_BUILDING", "Building", "Facilities"),
    ("FAC_PORT", "Port or named harbor facility", "Facilities"),
    ("FAC_STATION", "Station or terminal", "Facilities"),
    ("FAC_STADIUM", "Stadium or named sports facility", "Facilities"),
    ("FAC_DAM", "Dam", "Facilities"),
    ("FAC_MARKET", "Market", "Facilities"),
    ("FAC_OTHER", "Other facility", "Facilities"),
    ("ETHNICITY", "Ethnic identity", "Identity and language"),
    ("NATIONALITY", "Nationality or citizenship", "Identity and language"),
    ("RELIGION", "Religion or denomination", "Identity and language"),
    ("LANGUAGE", "Language", "Identity and language"),
    ("FESTIVAL", "Festival or named observance", "Events"),
    ("DISASTER", "Named disaster", "Events"),
    ("EVENT_OTHER", "Other named event", "Events"),
    ("PROJECT", "Named project or initiative", "Projects and initiatives"),
    ("BOOK", "Book", "Creative works"),
    ("FILM", "Film", "Creative works"),
    ("SONG", "Song", "Creative works"),
    ("WORK_OTHER", "Other named work or programme", "Creative works"),
    ("FOOD", "Food or dish name", "Products"),
    ("WEAPON", "Named weapon or weapon model", "Products"),
    ("PRODUCT_OTHER", "Other named product", "Products"),
    ("DISEASE", "Disease or medical condition", "Other named entities"),
    ("LAW", "Law or legal provision reference", "Other named entities"),
    ("AWARD", "Award", "Other named entities"),
    ("DATE", "Calendar date or period", "Temporal expressions"),
    ("YEAR", "Calendar year", "Temporal expressions"),
    ("MONTH", "Calendar month", "Temporal expressions"),
    ("DAY", "Weekday or calendar day", "Temporal expressions"),
    ("TIME", "Clock time or clock interval", "Temporal expressions"),
    ("DURATION", "Measured temporal length", "Temporal expressions"),
    ("OBSERVANCE", "Named commemorative or religious observance", "Temporal expressions"),
    ("MONEY", "Monetary amount", "Numerical expressions"),
    ("CURRENCY", "Qualified currency name", "Numerical expressions"),
    ("CARDINAL", "Cardinal numerical value", "Numerical expressions"),
    ("PERCENT", "Percentage or percentage range", "Numerical expressions"),
    ("QUANTITY", "Measured or counted quantity", "Numerical expressions"),
    ("UNIT", "Measurement unit currency or count classifier", "Numerical expressions"),
]


def upgrade() -> None:
    op.add_column(
        "entity_types",
        sa.Column("nestable", sa.Boolean, server_default=sa.false(), nullable=False),
    )
    op.add_column("entity_type_catalog", sa.Column("color", sa.String(9)))
    op.add_column(
        "projects", sa.Column("language", sa.String(10), server_default="my", nullable=False)
    )
    op.create_unique_constraint("uq_projects_name", "projects", ["name"])
    op.alter_column("projects", "tokenizer", server_default="oppaword")

    catalog = sa.table(
        "entity_type_catalog",
        sa.column("code", sa.String),
        sa.column("label", sa.String),
        sa.column("group_name", sa.String),
        sa.column("color", sa.String),
    )
    op.bulk_insert(
        catalog,
        [
            {"code": c, "label": lb, "group_name": g, "color": GROUP_COLORS[g]}
            for c, lb, g in CATALOG
        ],
    )


def downgrade() -> None:
    codes = ", ".join(f"'{c}'" for c, _, _ in CATALOG)
    op.execute(f"DELETE FROM entity_type_catalog WHERE code IN ({codes})")
    op.alter_column("projects", "tokenizer", server_default="myword")
    op.drop_constraint("uq_projects_name", "projects", type_="unique")
    op.drop_column("projects", "language")
    op.drop_column("entity_type_catalog", "color")
    op.drop_column("entity_types", "nestable")
