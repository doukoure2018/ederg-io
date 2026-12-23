import { formatNombre, LIBELLE_ECART, LIBELLE_MOUVEMENT_CANAL, type Reabonnements } from '../api'

interface Props {
  lignes: number
  mouvements: Record<string, number> | null
  recrutements: number
  recrutementsTnt: number
  rapproches: number
  surStockDepart: number
  avantStockDepart: number
  reabonnements?: Reabonnements
  ecarts: number
}

/** Les chiffres d'un rapport : utilisé pour l'aperçu avant import comme pour le détail après. */
export default function BilanImport({ lignes, mouvements, recrutements, recrutementsTnt, rapproches, surStockDepart, avantStockDepart, reabonnements, ecarts }: Props) {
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
            {[
              avantStockDepart > 0 && `${formatNombre.format(avantStockDepart)} d’avant le stock de départ`,
              `${formatNombre.format(surStockDepart)} sur le stock de départ`,
              `${formatNombre.format(rapproches - surStockDepart - avantStockDepart)} par numéro de décodeur`,
            ]
              .filter(Boolean)
              .join(', ')}
          </small>
        </div>
        <div>
          <dt>Écarts</dt>
          <dd>{formatNombre.format(ecarts)}</dd>
          <small className="muet">ventes à vérifier</small>
        </div>
      </dl>
      {avantStockDepart > 0 && (
        <p className="alerte ambre" role="status">
          {formatNombre.format(avantStockDepart)} vente(s) de ce rapport datent d’avant le comptage du stock de départ
          des points de vente. Ces décodeurs n’étaient déjà plus dans le stock compté : rien n’est déduit et ce ne
          sont pas des écarts.
        </p>
      )}
      {reabonnements?.satellite && reabonnements.tnt && (
        <div className="tableau-defilant">
          <table className="tableau">
            <thead>
              <tr>
                <th>Réabonnements</th>
                <th className="nombre">À échéance (REAAP)</th>
                <th className="nombre">D’avance (REAAV)</th>
                <th className="nombre">Total</th>
              </tr>
            </thead>
            <tbody>
              {(['satellite', 'tnt'] as const).map((cle) => (
                <tr key={cle}>
                  <td data-libelle="Réabonnements">{cle === 'satellite' ? 'Satellite (groupe KU)' : 'TNT'}</td>
                  <td data-libelle="À échéance (REAAP)" className="nombre">
                    {formatNombre.format(reabonnements[cle]!.echeance)}
                  </td>
                  <td data-libelle="D’avance (REAAV)" className="nombre">
                    {formatNombre.format(reabonnements[cle]!.avance)}
                  </td>
                  <td data-libelle="Total" className="nombre">
                    <strong>{formatNombre.format(reabonnements[cle]!.total)}</strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {mouvements && (
        <details className="lignes-rapport">
          <summary>Nombre de lignes du fichier par type d’opération</summary>
          <p className="muet petit-texte">
            Canal+ écrit plusieurs lignes pour une même opération (l’offre, la taxe, les options), satellite et TNT
            confondus : ces nombres comptent des lignes, pas des réabonnements ni des abonnés.
          </p>
          <dl className="repartition">
            {Object.entries(mouvements).map(([code, nombre]) => (
              <div key={code}>
                <dt>{(LIBELLE_MOUVEMENT_CANAL[code] ?? code).replace(' (lignes)', '')}</dt>
                <dd>{formatNombre.format(nombre)}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </>
  )
}

export function PastilleEcart({ code }: { code: string | null }) {
  if (!code) return <span className="pastille vert">Rapproché</span>
  return <span className="pastille rouge">{LIBELLE_ECART[code] ?? code}</span>
}
