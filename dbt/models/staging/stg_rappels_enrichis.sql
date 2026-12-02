select
    numero_fiche,
    type_danger,
    case when allergenes = '' then []::varchar[] else string_split(allergenes, '|') end as allergenes,
    resume_simple,
    model as modele_llm,
    prompt_version,
    enriched_at
from {{ source('enrichment', 'rappels_enrichis') }}
