select
    r.numero_fiche,
    r.date_publication,
    date_trunc('month', r.date_publication) as mois_publication,
    r.categorie_produit,
    r.sous_categorie_produit,
    r.marque_produit,
    r.libelle,
    r.nature_juridique_rappel,
    r.motif_rappel,
    r.risques_encourus,
    r.date_debut_commercialisation,
    r.date_fin_commercialisation,
    r.date_fin_procedure_rappel,
    r.lien_vers_la_fiche_rappel,
    e.type_danger,
    e.allergenes,
    e.resume_simple,
    e.enriched_at
from {{ ref('stg_rappels') }} r
left join {{ ref('stg_rappels_enrichis') }} e using (numero_fiche)
