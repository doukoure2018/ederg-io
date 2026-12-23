import { Link } from 'react-router-dom'
import { formatNombre, jour, type ActivitePdv } from '../api'

type Ligne = ActivitePdv & { jour?: string; rang?: number; localite?: string | null; stock?: number | null }

const nombre = (n: number) => (n === 0 ? <span className="muet">0</span> : formatNombre.format(n))

/**
 * Recrutements et réabonnements par point de vente, satellite et TNT côte à côte.
 * Avec `parJour`, chaque ligne est un point de vente à une date ; sinon c'est le cumul de la période.
 */
export default function ActiviteParPdv({ lignes, parJour = false, avecStock = false }: { lignes: Ligne[]; parJour?: boolean; avecStock?: boolean }) {
  const record = Math.max(1, ...lignes.map((l) => l.recrutements))
  const total = (cle: 'recrutements' | 'recrutements_tnt' | 'reabonnements' | 'reabonnements_tnt') =>
    lignes.reduce((somme, l) => somme + l[cle], 0)
  return (
    <div className="tableau-defilant">
      <table className="tableau">
        <thead>
          <tr>
            {parJour ? <th>Date</th> : <th>Rang</th>}
            <th>Point de vente</th>
            <th>Recrutements</th>
            <th className="nombre">Recrutements TNT</th>
            <th className="nombre">Réabonnements</th>
            <th className="nombre">Réabonnements TNT</th>
            {avecStock && <th className="nombre">Stock actuel</th>}
          </tr>
        </thead>
        <tbody>
          {lignes.map((l, i) => (
            <tr key={`${l.jour ?? ''}-${l.numdist}`}>
              {parJour ? <td data-libelle="Date">{l.jour ? jour(l.jour) : '—'}</td> : <td data-libelle="Rang">{l.rang ?? i + 1}</td>}
              <td data-libelle="Point de vente">
                {l.pdv_id ? <Link to={`/points-de-vente/${l.pdv_id}`}>{l.nom}</Link> : <strong>{l.nom ?? '—'}</strong>}
                <div className="muet petit-texte">
                  N° {l.numdist}
                  {l.localite ? ` · ${l.localite}` : ''}
                  {l.pdv_id === null ? ' · absent de votre liste' : ''}
                </div>
              </td>
              <td data-libelle="Recrutements">
                <div className="barre-perf">
                  <strong>{formatNombre.format(l.recrutements)}</strong>
                  <span aria-hidden="true">
                    <i style={{ width: `${(100 * l.recrutements) / record}%` }} />
                  </span>
                </div>
              </td>
              <td data-libelle="Recrutements TNT" className="nombre">
                {nombre(l.recrutements_tnt)}
              </td>
              <td data-libelle="Réabonnements" className="nombre">
                {nombre(l.reabonnements)}
              </td>
              <td data-libelle="Réabonnements TNT" className="nombre">
                {nombre(l.reabonnements_tnt)}
              </td>
              {avecStock && (
                <td data-libelle="Stock actuel" className="nombre">
                  {l.stock == null ? '—' : formatNombre.format(l.stock)}
                </td>
              )}
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td />
            <td>
              <strong>Total</strong>
            </td>
            <td>
              <strong>{formatNombre.format(total('recrutements'))}</strong>
            </td>
            <td className="nombre">
              <strong>{formatNombre.format(total('recrutements_tnt'))}</strong>
            </td>
            <td className="nombre">
              <strong>{formatNombre.format(total('reabonnements'))}</strong>
            </td>
            <td className="nombre">
              <strong>{formatNombre.format(total('reabonnements_tnt'))}</strong>
            </td>
            {avecStock && <td />}
          </tr>
        </tfoot>
      </table>
    </div>
  )
}
