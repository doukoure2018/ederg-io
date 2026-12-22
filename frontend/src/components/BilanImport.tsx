import { formatNombre, LIBELLE_ECART, LIBELLE_MOUVEMENT_CANAL } from '../api'

interface Props {
  lignes: number
  mouvements: Record<string, number> | null
  recrutements: number
  rapproches: number
  ecarts: number
}

/** Les chiffres d'un rapport : utilisé pour l'aperçu avant import comme pour le détail après. */
export default function BilanImport({ lignes, mouvements, recrutements, rapproches, ecarts }: Props) {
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
        </div>
        <div>
          <dt>Décodeurs rapprochés</dt>
          <dd>{formatNombre.format(rapproches)}</dd>
        </div>
        <div>
          <dt>Écarts</dt>
          <dd>{formatNombre.format(ecarts)}</dd>
        </div>
      </dl>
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
