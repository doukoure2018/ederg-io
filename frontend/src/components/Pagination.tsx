import { useState, type ReactNode } from 'react'
import { formatNombre } from '../api'

const TAILLES = [10, 20, 50, 100]

/** Numéros à montrer : la première, la dernière, et les voisines de la page courante. `0` = points de suspension. */
function numeros(page: number, pages: number): number[] {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1)
  const garde = new Set([1, pages, page - 1, page, page + 1].filter((n) => n >= 1 && n <= pages))
  if (page <= 3) [2, 3, 4].forEach((n) => garde.add(n))
  if (page >= pages - 2) [pages - 3, pages - 2, pages - 1].forEach((n) => garde.add(n))
  const tries = [...garde].sort((a, b) => a - b)
  return tries.flatMap((n, i) => (i > 0 && n - tries[i - 1] > 1 ? [0, n] : [n]))
}

/** Barre de pagination : « 21–40 sur 165 », numéros de page, et le nombre de lignes par page. */
export function BarrePagination(props: {
  total: number
  page: number
  taille: number
  onPage: (page: number) => void
  onTaille?: (taille: number) => void
}) {
  const { total, page, taille, onPage } = props
  const pages = Math.max(1, Math.ceil(total / taille))
  const debut = (page - 1) * taille + 1
  const fin = Math.min(total, page * taille)
  return (
    <nav className="pagination" aria-label="Pagination">
      <span className="muet">
        {formatNombre.format(debut)}–{formatNombre.format(fin)} sur {formatNombre.format(total)}
      </span>
      {pages > 1 && (
        <div className="pages">
          <button type="button" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Page précédente">
            ‹
          </button>
          {numeros(page, pages).map((n, i) =>
            n === 0 ? (
              <span key={`s${i}`} aria-hidden="true">
                …
              </span>
            ) : (
              <button type="button" key={n} className={n === page ? 'actif' : undefined} aria-current={n === page ? 'page' : undefined} onClick={() => onPage(n)}>
                {n}
              </button>
            ),
          )}
          <button type="button" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Page suivante">
            ›
          </button>
        </div>
      )}
      {props.onTaille && (
        <label className="par-page">
          Lignes par page
          <select value={taille} onChange={(e) => props.onTaille!(Number(e.target.value))}>
            {TAILLES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
      )}
    </nav>
  )
}

/**
 * Découpe une liste déjà chargée en pages. `children` reçoit les lignes de la page et le rang de la première.
 * Sous dix lignes il n'y a rien à paginer : la barre ne s'affiche pas.
 */
export default function Pagine<T>(props: { lignes: T[]; taille?: number; children: (lignes: T[], debut: number) => ReactNode }) {
  const [taille, setTaille] = useState(props.taille ?? 20)
  const [voulue, setPage] = useState(1)
  const total = props.lignes.length
  // Un filtre peut raccourcir la liste : on retombe alors sur la dernière page qui existe.
  const page = Math.min(voulue, Math.max(1, Math.ceil(total / taille)))
  const debut = (page - 1) * taille
  return (
    <>
      {props.children(props.lignes.slice(debut, debut + taille), debut)}
      {total > Math.min(TAILLES[0], taille) && (
        <BarrePagination
          total={total}
          page={page}
          taille={taille}
          onPage={setPage}
          onTaille={(t) => {
            setTaille(t)
            setPage(1)
          }}
        />
      )}
    </>
  )
}
