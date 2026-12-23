import { useEffect } from 'react'
import Icone from './Icone'

export const LONGUEUR_PIN = 4

/** Quatre points et un pavé de chiffres. Le clavier marche aussi (chiffres, Retour arrière). */
export default function PavePin(props: {
  valeur: string
  onChange: (valeur: string) => void
  inactif?: boolean
  libelle: string
}) {
  const { valeur, onChange, inactif } = props

  useEffect(() => {
    const touche = (e: KeyboardEvent) => {
      if (inactif || e.metaKey || e.ctrlKey || e.altKey) return
      const cible = e.target as HTMLElement
      if (cible.tagName === 'INPUT' || cible.tagName === 'TEXTAREA') return
      if (/^\d$/.test(e.key) && valeur.length < LONGUEUR_PIN) onChange(valeur + e.key)
      else if (e.key === 'Backspace') onChange(valeur.slice(0, -1))
    }
    window.addEventListener('keydown', touche)
    return () => window.removeEventListener('keydown', touche)
  }, [valeur, onChange, inactif])

  return (
    <div className="pin">
      <div className="pin-points" role="img" aria-label={`${props.libelle} : ${valeur.length} chiffre(s) sur ${LONGUEUR_PIN}`}>
        {Array.from({ length: LONGUEUR_PIN }, (_, i) => (
          <span key={i} className={i < valeur.length ? 'plein' : ''} />
        ))}
      </div>
      <div className="pin-pave">
        {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((c) => (
          <button key={c} type="button" disabled={inactif || valeur.length >= LONGUEUR_PIN} onClick={() => onChange(valeur + c)}>
            {c}
          </button>
        ))}
        <span />
        <button type="button" disabled={inactif || valeur.length >= LONGUEUR_PIN} onClick={() => onChange(valeur + '0')}>
          0
        </button>
        <button type="button" className="pin-effacer" aria-label="Effacer le dernier chiffre" disabled={inactif || valeur.length === 0} onClick={() => onChange(valeur.slice(0, -1))}>
          <Icone nom="effacer" taille={24} />
        </button>
      </div>
    </div>
  )
}
