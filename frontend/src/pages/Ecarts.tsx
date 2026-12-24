import { useGere } from '../auth'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, EXPLICATION_ECART, formatNombre, LIBELLE_ECART, messageErreur, type Recrutement } from '../api'
import BoutonExport from '../components/BoutonExport'
import TableRecrutements from '../components/TableRecrutements'
import TraiterEcart from '../components/TraiterEcart'

export default function Ecarts() {
  const gere = useGere()
  const [liste, setListe] = useState<Recrutement[] | null>(null)
  const [traites, setTraites] = useState(false)
  const [type, setType] = useState('')
  const [erreur, setErreur] = useState('')
  const [aTraiter, setATraiter] = useState<Recrutement | null>(null)

  const charger = useCallback(async () => {
    try {
      setListe(await api<Recrutement[]>(`/api/ecarts?traites=${traites}`))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [traites])

  useEffect(() => {
    charger()
  }, [charger])

  async function rouvrir(r: Recrutement) {
    try {
      await api(`/api/ecarts/${r.id}/rouvrir`, { method: 'POST' })
      charger()
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }

  const types = useMemo(() => {
    const compte = new Map<string, number>()
    for (const e of liste ?? []) if (e.ecart) compte.set(e.ecart, (compte.get(e.ecart) ?? 0) + 1)
    return [...compte.entries()].sort((a, b) => b[1] - a[1])
  }, [liste])

  const visibles = (liste ?? []).filter((e) => !type || e.ecart === type)

  return (
    <>
      <h1>Écarts</h1>
      <p className="muet">
        Un écart est une vente déclarée par Canal+ que le système n’arrive pas à faire correspondre à son stock : un
        point à vérifier, pas forcément une erreur. Une fois la cause corrigée, réimportez le rapport et l’écart
        disparaît.
      </p>
      {types.length > 0 && (
        <details className="aide-ecarts">
          <summary>Que veut dire chaque écart ?</summary>
          <ul className="liste-ecarts">
            {types.map(([code]) => (
              <li key={code}>
                <strong>{LIBELLE_ECART[code] ?? code}</strong>
                {EXPLICATION_ECART[code] && <span className="muet">{EXPLICATION_ECART[code]}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}

      <div className="filtres">
        <select aria-label="Type d’écart" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">Tous les types ({formatNombre.format(liste?.length ?? 0)})</option>
          {types.map(([code, nombre]) => (
            <option key={code} value={code}>
              {LIBELLE_ECART[code] ?? code} ({formatNombre.format(nombre)})
            </option>
          ))}
        </select>
        <label className="case">
          <input
            type="checkbox"
            checked={traites}
            onChange={(e) => {
              setTraites(e.target.checked)
              setType('')
            }}
          />
          Voir les écarts déjà traités
        </label>
        <BoutonExport chemin={`/api/exports/ecarts?traites=${traites}`} />
      </div>

      {erreur && (
        <p className="alerte" role="alert">
          {erreur}{' '}
          <button className="lien" onClick={charger}>
            Réessayer
          </button>
        </p>
      )}
      {liste === null && !erreur && <p className="muet">Chargement…</p>}
      {liste !== null && visibles.length === 0 && (
        <p className="muet vide">{traites ? 'Aucun écart traité.' : 'Aucun écart à traiter.'}</p>
      )}
      {visibles.length > 0 && (
        <TableRecrutements recrutements={visibles} avecRapport onTraiter={gere ? setATraiter : undefined} onRouvrir={gere ? rouvrir : undefined} />
      )}
      {liste !== null && liste.length >= 2000 && (
        <p className="muet petit-texte">Seuls les 2 000 premiers écarts sont affichés.</p>
      )}

      {aTraiter && (
        <TraiterEcart
          ecart={aTraiter}
          onFermer={() => setATraiter(null)}
          onTraite={() => {
            setATraiter(null)
            charger()
          }}
        />
      )}
    </>
  )
}
