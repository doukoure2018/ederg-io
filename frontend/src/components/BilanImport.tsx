import { formatNombre, LIBELLE_ECART, LIBELLE_MOUVEMENT_CANAL } from '../api'

interface Props {
  lignes: number
  mouvements: Record<string, number> | null
  recrutements: number
  recrutementsTnt: number
  rapproches: number
  surStockDepart: number
  ecarts: number
}

/** Les chiffres d'un rapport : utilisé pour l'aperçu avant import comme pour le détail après. */
export default function BilanImport({ lignes, mouvements, recrutements, recrutementsTnt, rapproches, surStockDepart, ecarts }: Props) {
  return (
    <>
      <dl className="chiffres">
        <div>
          <dt>Lignes lues</dt>
          <dd>{formatNombre.format(lignes)}</dd>
        </div>
        <div>
          <dt>Recrutements</dt>
          <dd>{formatNombre.format(recrutements)}</dd>
          <small className="muet">satellite (CREAT, groupe KU) : un décodeur vendu chacun</small>
        </div>
        <div>
          <dt>Recrutements TNT</dt>
          <dd>{formatNombre.format(recrutementsTnt)}</dd>
          <small className="muet">CREAT du tableau TNT, hors stock de décodeurs</small>
        </div>
        <div>
          <dt>Ventes expliquées</dt>
          <dd>{formatNombre.format(rapproches)}</dd>
          <small className="muet">
            {formatNombre.format(surStockDepart)} sur le stock de départ, {formatNombre.format(rapproches - surStockDepart)} par
            numéro de décodeur
          </small>
        </div>
        <div>
          <dt>Écarts</dt>
          <dd>{formatNombre.format(ecarts)}</dd>
          <small className="muet">ventes à vérifier</small>
        </div>
      </dl>
      {mouvements && (
        <p className="muet petit-texte" style={{ marginBottom: '0.35rem' }}>
          Lignes du rapport par type d’opération. Canal+ écrit plusieurs lignes pour un même abonné : ces nombres
          comptent des lignes, pas des abonnés.
        </p>
      )}
      {mouvements && (
        <dl className="repartition">
          {Object.entries(mouvements).map(([code, nombre]) => (
            <div key={code}>
              <dt>{LIBELLE_MOUVEMENT_CANAL[code] ?? code}</dt>
              <dd>{formatNombre.format(nombre)}</dd>
            </div>
          ))}
        </dl>
      )}
    </>
  )
}

export function PastilleEcart({ code }: { code: string | null }) {
  if (!code) return <span className="pastille vert">Rapproché</span>
  return <span className="pastille rouge">{LIBELLE_ECART[code] ?? code}</span>
}
