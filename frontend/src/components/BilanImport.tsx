import { formatNombre, LIBELLE_ECART, LIBELLE_MOUVEMENT_CANAL, ORDRE_MOUVEMENT_CANAL, type Reabonnements } from '../api'

interface Props {
  lignes: number
  mouvements: Record<string, number> | null
  recrutements: number
  recrutementsTnt: number
  rapproches: number
  surStockDepart: number
  avantStockDepart: number
  reabonnements?: Reabonnements
  operations?: Record<string, { satellite: number; tnt: number }>
  vad?: { recrut_sat?: number; recrut_tnt?: number; reabo?: number }
  ecarts: number
}

/** Les chiffres d'un rapport : utilisé pour l'aperçu avant import comme pour le détail après. */
export default function BilanImport({ lignes, mouvements, recrutements, recrutementsTnt, rapproches, surStockDepart, avantStockDepart, reabonnements, operations, vad, ecarts }: Props) {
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
      {operations && Object.keys(operations).length > 0 && (
        <div className="tableau-defilant">
          <table className="tableau en-grille">
            <thead>
              <tr>
                <th>Opérations du rapport</th>
                <th className="nombre">Satellite (groupe KU)</th>
                <th className="nombre">TNT</th>
                <th className="nombre">Total</th>
              </tr>
            </thead>
            <tbody>
              {codes(operations).map((code) => (
                <tr key={code}>
                  <td data-libelle="Opération">
                    {LIBELLE_MOUVEMENT_CANAL[code] ?? code} <span className="muet petit-texte">{code}</span>
                  </td>
                  <td data-libelle="Satellite" className="nombre">
                    {formatNombre.format(operations[code].satellite)}
                  </td>
                  <td data-libelle="TNT" className="nombre">
                    {formatNombre.format(operations[code].tnt)}
                  </td>
                  <td data-libelle="Total" className="nombre">
                    <strong>{formatNombre.format(operations[code].satellite + operations[code].tnt)}</strong>
                  </td>
                </tr>
              ))}
            </tbody>
            {reabonnements?.satellite && reabonnements.tnt && (
              <tfoot>
                <tr>
                  <td>
                    <strong>Réabonnements</strong> <span className="muet petit-texte">REAAP + REAAV</span>
                  </td>
                  <td className="nombre">
                    <strong>{formatNombre.format(reabonnements.satellite.total)}</strong>
                  </td>
                  <td className="nombre">
                    <strong>{formatNombre.format(reabonnements.tnt.total)}</strong>
                  </td>
                  <td className="nombre">
                    <strong>{formatNombre.format(reabonnements.satellite.total + reabonnements.tnt.total)}</strong>
                  </td>
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
      {vad && vad.recrut_sat != null && (
        <dl className="chiffres part-vad">
          <div>
            <dt>Recrutements VAD</dt>
            <dd>{formatNombre.format(vad.recrut_sat)}</dd>
            <small className="muet">satellite, points de vente VAD</small>
          </div>
          <div>
            <dt>Recrutements VAD TNT</dt>
            <dd>{formatNombre.format(vad.recrut_tnt ?? 0)}</dd>
            <small className="muet">TNT, points de vente VAD</small>
          </div>
          <div>
            <dt>Réabonnements VAD</dt>
            <dd>{formatNombre.format(vad.reabo ?? 0)}</dd>
            <small className="muet">REAAP + REAAV, points de vente VAD</small>
          </div>
        </dl>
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
                <dt>{LIBELLE_MOUVEMENT_CANAL[code] ?? code}</dt>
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

function codes(operations: Record<string, unknown>) {
  const connus = ORDRE_MOUVEMENT_CANAL.filter((code) => code in operations)
  return [...connus, ...Object.keys(operations).filter((code) => !ORDRE_MOUVEMENT_CANAL.includes(code)).sort()]
}
