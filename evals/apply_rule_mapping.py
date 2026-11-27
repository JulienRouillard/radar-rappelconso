import csv

PRIORITY = [
    "listeria", "salmonelle", "e_coli", "autre_microbiologique",
    "contaminant_chimique", "allergene_non_declare", "corps_etranger",
    "defaut_securite", "non_conformite_etiquetage",
    "defaut_fabrication_conditionnement", "risque_environnemental", "autre",
]

MAPPING = {
    "listeria monocytogenes (agent responsable de la listériose)": "listeria",
    "salmonella spp (agent responsable de la salmonellose)": "salmonelle",
    "escherichia coli shiga toxinogène (stec)": "e_coli",
    "escherichia coli": "e_coli",
    "autres contaminants biologiques": "autre_microbiologique",
    "clostridium botulinum (agent responsable du botulisme)": "autre_microbiologique",
    "staphylococcus aureus (agent responsable d'intoxination staphylococcique)": "autre_microbiologique",
    "bacillus cereus": "autre_microbiologique",
    "norovirus": "autre_microbiologique",
    "vibrio vulnificus": "autre_microbiologique",
    "vibrio parahaemolyticus": "autre_microbiologique",
    "clostridium perfringens": "autre_microbiologique",
    "brucella spp  (agent responsable de la brucellose)": "autre_microbiologique",
    "campylobacter spp (agent responsable de la campylobactériose)": "autre_microbiologique",
    "pseudomonas": "autre_microbiologique",
    "virus de l'hépatite e": "autre_microbiologique",
    "risque microbiologique": "autre_microbiologique",
    "parasites des poissons / céphalopodes marins (ex : anisakis, pseudoterranova)": "autre_microbiologique",
    "parasites de viandes d'équidés et suidés, porc, sanglier, (ex : trichinella)": "autre_microbiologique",
    "substances allergisantes non déclarées": "allergene_non_declare",
    "autres contaminants chimiques": "contaminant_chimique",
    "dépassement des limites autorisées de pesticides": "contaminant_chimique",
    "produits phytosanitaires non autorisés": "contaminant_chimique",
    "risque chimique": "contaminant_chimique",
    "présence de substance interdite": "contaminant_chimique",
    "substances interdites (au sens du règlement ue 37/2010)": "contaminant_chimique",
    "additifs et arômes dépassement des seuils de sécurité": "contaminant_chimique",
    "additifs et arômes non autorisés": "contaminant_chimique",
    "toxines endogènes : histamine": "contaminant_chimique",
    "aflatoxines": "contaminant_chimique",
    "datura (alcaloïdes tropaniques)": "contaminant_chimique",
    "eléments traces métalliques (métaux lourds : plomb, mercure, cadmium...)": "contaminant_chimique",
    "résidus de médicaments vétérinaires": "contaminant_chimique",
    "hydrocarbures aromatiques polycycliques": "contaminant_chimique",
    "biotoxines marines dsp (toxines diarrhéiques)": "contaminant_chimique",
    "biotoxines marines asp (toxines amnésiantes)": "contaminant_chimique",
    "biotoxines marines psp (toxines paralysantes)": "contaminant_chimique",
    "patuline": "contaminant_chimique",
    "présence ogm": "contaminant_chimique",
    "dioxines polychlorobiphényles": "contaminant_chimique",
    "inertes (verre, métal, plastique, papier, textile…)": "corps_etranger",
    "non inertes (insectes larves etc)": "corps_etranger",
    "blessures": "defaut_securite",
    "incendie": "defaut_securite",
    "choc électrique": "defaut_securite",
    "étouffement": "defaut_securite",
    "suffocation": "defaut_securite",
    "asphyxie": "defaut_securite",
    "strangulation": "defaut_securite",
    "etranglement": "defaut_securite",
    "coincement": "defaut_securite",
    "noyade": "defaut_securite",
    "coupures": "defaut_securite",
    "brûlures": "defaut_securite",
    "dommages internes": "defaut_securite",
    "arrêt respiratoire": "defaut_securite",
    "dommage à la vue": "defaut_securite",
    "dommages à la vue": "defaut_securite",
    "lésion auditive": "defaut_securite",
    "perturbation électromagnétique": "defaut_securite",
    "anomalie d'étiquetage": "non_conformite_etiquetage",
    "défaut de fabrication, défaut d'étanchéité (ex: micro fuites, thermoscellage défectueux) ou anomalies de conditionnement": "defaut_fabrication_conditionnement",
    "environnement": "risque_environnemental",
    "risque environnemental": "risque_environnemental",
    "autre risque": "autre",
    "risque sanitaire/autre": "autre",
    "sécurité": "autre",
}

# Valeurs volontairement sans mapping fixe : trop vagues pour une règle mécanique fiable.
AMBIGUOUS = {
    "intoxication": "vague : intoxication alimentaire générique, souvent liée à un agent déjà tagué par ailleurs",
    "dépassement de seuils de sécurité": "vague : ne précise pas de quel seuil il s'agit",
    "modifications organoleptiques": "ambigu : défaut de fabrication/conservation, pas forcément un contaminant",
}


def classify(risques_raw: str):
    tags = [t.strip() for t in risques_raw.split("|")]
    candidates = []
    flags = []
    for tag in tags:
        if tag in AMBIGUOUS:
            flags.append(f'"{tag}" ({AMBIGUOUS[tag]})')
        elif tag in MAPPING:
            candidates.append(MAPPING[tag])
        else:
            flags.append(f'"{tag}" (valeur non reconnue)')

    if not candidates:
        return None, flags, len(tags) > 1

    candidates = sorted(set(candidates), key=PRIORITY.index)
    proposal = candidates[0]
    multi_tag_conflict = len(tags) > 1 and len(set(candidates)) > 1
    return proposal, flags, multi_tag_conflict


with open("evals/gold_extraction.csv", encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f, delimiter=";"))

auto, to_review = [], []
for row in rows:
    proposal, flags, conflict = classify(row["risques_encourus"])
    needs_allergen = proposal == "allergene_non_declare"
    if flags or conflict or needs_allergen or proposal is None:
        to_review.append((row, proposal, flags, conflict, needs_allergen))
    else:
        row["type_danger"] = proposal
        auto.append(row)

print(f"Auto-rempli (règle mécanique, sans ambiguïté) : {len(auto)}")
print(f"À valider avec toi : {len(to_review)}")

with open("evals/gold_extraction.csv", "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys(), delimiter=";")
    writer.writeheader()
    writer.writerows(rows)

import json
with open("evals/_to_review.json", "w", encoding="utf-8") as f:
    json.dump(
        [
            {
                "numero_fiche": r["numero_fiche"],
                "categorie_produit": r["categorie_produit"],
                "motif_rappel": r["motif_rappel"],
                "risques_encourus": r["risques_encourus"],
                "description": r["description_complementaire_risque"],
                "proposal": proposal,
                "flags": flags,
                "conflict": conflict,
                "needs_allergen": needs_allergen,
            }
            for r, proposal, flags, conflict, needs_allergen in to_review
        ],
        f, ensure_ascii=False, indent=2,
    )
