"""Stock détenu par les points de vente : décodeurs numérotés (livrés par commande) + stock de départ.

Le stock de départ est une quantité déclarée à une date. Il n'a pas de numéros : chaque vente du
rapport Canal+ dont la carte est inconnue du système le fait baisser d'une unité.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import Decodeur, EtatDecodeur, ImportRapport, PointDeVente, Recrutement


def jour_de_vente():
    """Le jour du recrutement ; à défaut d'heure dans le rapport, le premier jour du rapport."""
    return func.coalesce(func.date(Recrutement.date_vente), ImportRapport.date_debut)


@dataclass(frozen=True)
class StockPdv:
    numerotes: int = 0  # décodeurs suivis par numéro, encore chez le point de vente
    sans_numero: int = 0  # reste du stock de départ
    vendus: int = 0  # décodeurs numérotés vendus + ventes imputées au stock de départ
    tnt: int = 0  # dans `numerotes`, les décodeurs TNT
    nu: int = 0  # dans `numerotes`, les décodeurs nus

    @property
    def stock(self) -> int:
        return self.numerotes + self.sans_numero


def ventes_sur_depart(db: Session, depuis: date | None = None) -> dict[int, int]:
    """Par point de vente : ventes imputées à son stock de départ, depuis la date de sa situation."""
    jour = jour_de_vente()
    requete = (
        select(Recrutement.pdv_id, func.count())
        .join(ImportRapport, ImportRapport.id == Recrutement.import_id)
        .join(PointDeVente, PointDeVente.id == Recrutement.pdv_id)
        .where(ImportRapport.statut == "ACTIF", Recrutement.sur_stock_depart, jour >= PointDeVente.stock_depart_le)
        .group_by(Recrutement.pdv_id)
    )
    if depuis is not None:
        requete = requete.where(jour >= depuis)
    return dict(db.execute(requete).all())


def stocks_pdv(db: Session) -> dict[int, StockPdv]:
    """Tous les points de vente qui détiennent ou ont détenu quelque chose."""
    chez_pdv, vendu = EtatDecodeur.CHEZ_PDV.value, EtatDecodeur.VENDU.value
    numerotes = {
        pdv_id: (int(stock), int(vendus), int(tnt), int(nu))
        for pdv_id, stock, vendus, tnt, nu in db.execute(
            select(
                Decodeur.pdv_id,
                func.sum(case((Decodeur.etat == chez_pdv, 1), else_=0)),
                func.sum(case((Decodeur.etat == vendu, 1), else_=0)),
                func.sum(case(((Decodeur.etat == chez_pdv) & (Decodeur.type == "TNT"), 1), else_=0)),
                func.sum(case(((Decodeur.etat == chez_pdv) & (Decodeur.type == "NU"), 1), else_=0)),
            )
            .where(Decodeur.etat.in_([chez_pdv, vendu]), Decodeur.pdv_id.is_not(None))
            .group_by(Decodeur.pdv_id)
        )
    }
    departs = dict(db.execute(select(PointDeVente.id, PointDeVente.stock_depart).where(PointDeVente.stock_depart > 0)).all())
    consommes = ventes_sur_depart(db)
    return {
        pdv_id: StockPdv(
            numerotes=numerotes.get(pdv_id, (0, 0, 0, 0))[0],
            tnt=numerotes.get(pdv_id, (0, 0, 0, 0))[2],
            nu=numerotes.get(pdv_id, (0, 0, 0, 0))[3],
            sans_numero=max(0, departs.get(pdv_id, 0) - consommes.get(pdv_id, 0)),
            vendus=numerotes.get(pdv_id, (0, 0, 0, 0))[1] + consommes.get(pdv_id, 0),
        )
        for pdv_id in set(numerotes) | set(departs) | set(consommes)
    }
