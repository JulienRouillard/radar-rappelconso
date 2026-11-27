from typing import Literal

from pydantic import BaseModel, Field

TypeDanger = Literal[
    "listeria",
    "salmonelle",
    "e_coli",
    "autre_microbiologique",
    "allergene_non_declare",
    "contaminant_chimique",
    "corps_etranger",
    "defaut_securite",
    "non_conformite_etiquetage",
    "defaut_fabrication_conditionnement",
    "risque_environnemental",
    "autre",
]

Allergene = Literal[
    "gluten",
    "crustaces",
    "oeufs",
    "poissons",
    "arachides",
    "soja",
    "lait",
    "fruits_a_coque",
    "celeri",
    "moutarde",
    "sesame",
    "sulfites",
    "lupin",
    "mollusques",
]


class ExtractionRappel(BaseModel):
    type_danger: TypeDanger = Field(description="Catégorie unique de danger principal de la fiche.")
    allergenes: list[Allergene] = Field(
        default_factory=list,
        description="Allergènes des 14 allergènes UE concernés. Vide si type_danger != allergene_non_declare.",
    )
    resume_simple: str = Field(description="Une phrase en français courant résumant le rappel pour un non-spécialiste.")
