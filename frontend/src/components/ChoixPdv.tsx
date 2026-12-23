import { useEffect, useId, useRef, useState } from 'react'
import type { PointDeVente } from '../api'

const simple = (texte: string) =>
  texte
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()

/** Champ de recherche d'un point de vente : on tape quelques lettres du nom ou du numéro, on choisit dans la liste. */
export default function ChoixPdv(props: { pdvs: PointDeVente[]; valeur: string; onChoisir: (id: string) => void }) {
  const { pdvs, valeur, onChoisir } = props
  const choisi = pdvs.find((p) => String(p.id) === valeur)
  const [texte, setTexte] = useState('')
  const [ouvert, setOuvert] = useState(false)
  const [actif, setActif] = useState(0)
  const boite = useRef<HTMLDivElement>(null)
  const idListe = useId()

  useEffect(() => {
    setTexte(choisi ? choisi.nom : '')
  }, [choisi])

  const motif = simple(texte.trim())
  const propositions = (
    motif && texte !== choisi?.nom ? pdvs.filter((p) => simple(p.nom).includes(motif) || (p.numero ?? "").includes(motif)) : pdvs
  ).slice(0, 8)

  function choisir(p: PointDeVente | null) {
    onChoisir(p ? String(p.id) : '')
    setTexte(p ? p.nom : '')
    setOuvert(false)
  }

  function fermer() {
    setOuvert(false)
    setTexte(choisi ? choisi.nom : '')
  }

  return (
    <div
      className="filtre-pdv"
      ref={boite}
      onBlur={(e) => {
        if (!boite.current?.contains(e.relatedTarget)) fermer()
      }}
    >
      <input
        type="text"
        role="combobox"
        aria-label="Point de vente"
        aria-expanded={ouvert}
        aria-controls={idListe}
        aria-autocomplete="list"
        autoComplete="off"
        placeholder="Tous les points de vente"
        value={texte}
        onFocus={(e) => {
          e.target.select()
          setOuvert(true)
        }}
        onChange={(e) => {
          setTexte(e.target.value)
          setActif(0)
          setOuvert(true)
          if (e.target.value === '' && valeur) onChoisir('')
        }}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') {
            e.preventDefault()
            setOuvert(true)
            setActif((a) => Math.min(a + 1, propositions.length - 1))
          } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setActif((a) => Math.max(a - 1, 0))
          } else if (e.key === 'Enter' && ouvert && propositions[actif]) {
            e.preventDefault()
            choisir(propositions[actif])
          } else if (e.key === 'Escape') {
            fermer()
          }
        }}
      />
      {valeur && (
        <button type="button" className="filtre-pdv-effacer" aria-label="Tous les points de vente" onClick={() => choisir(null)}>
          ×
        </button>
      )}
      {ouvert && (
        <ul id={idListe} role="listbox" className="filtre-pdv-liste">
          {propositions.length === 0 && <li className="muet">Aucun point de vente ne correspond.</li>}
          {propositions.map((p, i) => (
            <li
              key={p.id}
              role="option"
              aria-selected={i === actif}
              className={i === actif ? 'actif' : undefined}
              // mousedown et non click : le choix doit passer avant la perte de focus du champ
              onMouseDown={(e) => {
                e.preventDefault()
                choisir(p)
              }}
              onMouseEnter={() => setActif(i)}
            >
              {p.nom} {p.numero && <span className="muet">{p.numero}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
