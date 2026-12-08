"""Le contrat entre l'orchestrateur (main.py) et les étapes.

Chaque module de etapes/ expose : executer(contexte, entrees) -> Resultat
  contexte : les ressources partagées (NuExtract, chargé une seule fois)
  entrees  : {nom_etape: Resultat} des étapes dont elle dépend
Les données passent par les fichiers de Storage/ ; le Resultat sert à enchaîner et à informer.
"""

import gc
from dataclasses import dataclass, field


@dataclass
class Resultat:
    statut: str = "rien"                              # "ok", "rien", "echec" ou "ignoree"
    produits: list = field(default_factory=list)      # ce que l'étape a créé ou modifié
    en_attente: list = field(default_factory=list)    # à valider par un humain
    erreurs: list = field(default_factory=list)       # éléments en échec (les autres sont traités)
    message: str = ""

    @classmethod
    def de(cls, produits=(), erreurs=(), **autres):
        """'ok' s'il y a eu du travail (réussi ou non), sinon 'rien'."""
        return cls("ok" if produits or erreurs else "rien", list(produits), erreurs=list(erreurs), **autres)


class Contexte:
    """Ressources partagées entre les étapes d'un même lancement."""

    def __init__(self):
        self._nuextract = None

    def nuextract(self):
        if self._nuextract is None:
            from commun.nuextract import NuExtract  # import tardif : chargé seulement s'il y a du travail
            self._nuextract = NuExtract()
        return self._nuextract

    def liberer(self):
        """Rend la mémoire de NuExtract avant le chargement de Granite."""
        self._nuextract = None
        gc.collect()
