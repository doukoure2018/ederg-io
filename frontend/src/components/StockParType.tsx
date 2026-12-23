import { formatNombre, LIBELLE_TYPE, TYPES_DECODEUR, type TypeDecodeur } from '../api'

/** Petite étiquette de couleur pour un type de décodeur. */
export function PastilleType({ type }: { type: TypeDecodeur }) {
  return <span className={`pastille type-${type.toLowerCase()}`}>{LIBELLE_TYPE[type]}</span>
}

/** « Satellite 181 · TNT 4 · Nu 2 » : une quantité par type, les types à zéro en gris. */
export default function StockParType({ quantites }: { quantites: Record<TypeDecodeur, number> }) {
  return (
    <span className="stock-par-type">
      {TYPES_DECODEUR.map((t) => (
        <span key={t.cle} className={quantites[t.cle] === 0 ? 'muet' : undefined}>
          {t.libelle} <strong>{formatNombre.format(quantites[t.cle])}</strong>
        </span>
      ))}
    </span>
  )
}
