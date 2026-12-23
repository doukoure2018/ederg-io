import { useState } from 'react'
import { formatNombre, jour } from '../api'

interface Jour {
  jour: string
  recrutements: number
  reabonnements: number
}

/** Graduation « ronde » juste au-dessus du maximum : 7 → 10, 33 → 40, 180 → 200. */
function plafond(max: number): number {
  if (max <= 4) return 4
  const pas = 10 ** Math.floor(Math.log10(max))
  return [1, 2, 4, 5, 10].map((m) => m * pas).find((v) => v >= max) ?? max
}

/** Recrutements par jour de rapport. Une seule série, une seule échelle ; le détail est au survol. */
export function BarresJours({ jours }: { jours: Jour[] }) {
  const [survol, setSurvol] = useState<number | null>(null)
  const L = 640
  const H = 220
  const gauche = 34
  const bas = 26
  const haut = 10
  const max = plafond(Math.max(...jours.map((j) => j.recrutements), 1))
  const zone = L - gauche - 6
  const pas = zone / jours.length
  const largeur = Math.min(28, Math.max(3, pas - 2))
  const y = (v: number) => haut + (H - haut - bas) * (1 - v / max)
  // Au plus 7 dates sous l'axe, sinon elles se chevauchent.
  const chaque = Math.max(1, Math.ceil(jours.length / 7))
  const actif = survol !== null ? jours[survol] : null

  return (
    <div className="graphique" onPointerLeave={() => setSurvol(null)}>
      <svg viewBox={`0 0 ${L} ${H}`} role="img" aria-label={`Recrutements par jour sur ${jours.length} rapport(s)`}>
        {[0, 0.5, 1].map((part) => (
          <g key={part}>
            <line className="grille-trait" x1={gauche} x2={L} y1={y(max * part)} y2={y(max * part)} />
            <text className="axe" x={gauche - 6} y={y(max * part) + 4} textAnchor="end">
              {formatNombre.format(max * part)}
            </text>
          </g>
        ))}
        {jours.map((j, i) => {
          const x = gauche + pas * i + (pas - largeur) / 2
          const h = Math.max(j.recrutements > 0 ? 2 : 0, y(0) - y(j.recrutements))
          const r = Math.min(4, largeur / 2, h)
          return (
            <g key={j.jour}>
              {h > 0 && (
                <path
                  className={survol === i ? 'barre-jour survolee' : 'barre-jour'}
                  d={`M${x},${y(0)} v${-(h - r)} q0,${-r} ${r},${-r} h${largeur - 2 * r} q${r},0 ${r},${r} v${h - r} z`}
                />
              )}
              {i % chaque === 0 && (
                <text className="axe" x={x + largeur / 2} y={H - 8} textAnchor="middle">
                  {jour(j.jour).slice(0, 5)}
                </text>
              )}
              {/* Zone de survol sur toute la hauteur : plus facile à viser que la barre. */}
              <rect
                x={gauche + pas * i}
                y={0}
                width={pas}
                height={H - bas}
                fill="transparent"
                tabIndex={0}
                aria-label={`${jour(j.jour)} : ${j.recrutements} recrutements, ${j.reabonnements} réabonnements`}
                onPointerEnter={() => setSurvol(i)}
                onFocus={() => setSurvol(i)}
                onBlur={() => setSurvol(null)}
              />
            </g>
          )
        })}
      </svg>
      {actif && survol !== null && (
        <div
          className="infobulle"
          style={{ left: `${((gauche + pas * (survol + 0.5)) / L) * 100}%`, top: `${(y(actif.recrutements) / H) * 100}%` }}
        >
          <strong>{jour(actif.jour)}</strong>
          <span>{formatNombre.format(actif.recrutements)} recrutements</span>
          <span>{formatNombre.format(actif.reabonnements)} réabonnements</span>
        </div>
      )}
    </div>
  )
}

/** Répartition d'un total en quelques parts. La légende porte les libellés et les chiffres. */
export function Anneau({ parts, titreCentre }: { parts: { libelle: string; valeur: number }[]; titreCentre: string }) {
  const total = parts.reduce((s, p) => s + p.valeur, 0)
  const R = 54
  const tour = 2 * Math.PI * R
  let debut = 0

  return (
    <div className="anneau">
      <svg viewBox="0 0 140 140" role="img" aria-label={`${titreCentre} : ${total}`}>
        <circle className="anneau-fond" cx="70" cy="70" r={R} />
        {total > 0 &&
          parts.map((p, i) => {
            const longueur = (p.valeur / total) * tour
            // 2 px laissés entre deux parts, pour qu'elles se distinguent sans compter sur la couleur.
            const visible = Math.max(0, longueur - (parts.filter((q) => q.valeur > 0).length > 1 ? 2 : 0))
            const arc = (
              <circle
                key={p.libelle}
                className={`serie-${i + 1}`}
                cx="70"
                cy="70"
                r={R}
                strokeDasharray={`${visible} ${tour - visible}`}
                strokeDashoffset={-debut}
                transform="rotate(-90 70 70)"
              >
                <title>{`${p.libelle} : ${formatNombre.format(p.valeur)}`}</title>
              </circle>
            )
            debut += longueur
            return p.valeur > 0 ? arc : null
          })}
        <text className="anneau-total" x="70" y="70" textAnchor="middle">
          {formatNombre.format(total)}
        </text>
        <text className="axe" x="70" y="88" textAnchor="middle">
          {titreCentre}
        </text>
      </svg>
      <ul className="legende">
        {parts.map((p, i) => (
          <li key={p.libelle}>
            <span className={`puce serie-${i + 1}`} aria-hidden="true" />
            <span>{p.libelle}</span>
            <strong>{formatNombre.format(p.valeur)}</strong>
            <span className="muet">{total > 0 ? `${Math.round((100 * p.valeur) / total)} %` : '—'}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
