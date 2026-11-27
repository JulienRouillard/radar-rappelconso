select
    numero_fiche,
    date_publication,
    date_trunc('month', date_publication) as mois_publication,
    categorie_produit,
    sous_categorie_produit,
    marque_produit,
    nature_juridique_rappel,
    motif_rappel,
    risques_encourus,
    date_debut_commercialisation,
    date_fin_commercialisation,
    date_fin_procedure_rappel,
    lien_vers_la_fiche_rappel
from {{ ref('stg_rappels') }}
