import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, formatDate, formatNombre, LIBELLE_ETAT, messageErreur, type Decodeur, type PointDeVente } from '../api'
import BoutonExport from '../components/BoutonExport'

const TAILLE = 50
const COULEUR: Record<string, string> = { CHEZ_PDV: 'pastille vert', VENDU: 'pastille gris', RETIRE: 'pastille ambre' }

/** Tous les décodeurs remis aux points de vente par une commande validée. */
export default function Decodeurs() {
  const [pdvs, setPdvs] = useState<PointDeVente[]>([])
  const [pdvId, setPdvId] = useState('')
  const [etat, setEtat] = useState('')
  const [du, setDu] = useState('')
  const [au, setAu] = useState('')
  const [recherche, setRecherche] = useState('')
  const [page, setPage] = useState(1)
  const [resultat, setResultat] = useState<{ total: number; elements: Decodeur[] } | null>(null)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    api<PointDeVente[]>('/api/points-de-vente')
      .then(setPdvs)
      .catch(() => undefined)
  }, [])

  // Les mêmes filtres servent à la liste et aux exports : un export contient ce que l'écran montre.
  const filtres = new URLSearchParams({ transferes: 'true' })
  if (pdvId) filtres.set('pdv_id', pdvId)
  if (etat) filtres.set('etat', etat)
  if (du) filtres.set('du', du)
  if (au) filtres.set('au', au)
  if (recherche.trim()) filtres.set('recherche', recherche.trim())
  const requete = filtres.toString()

  const charger = useCallback(async () => {
    try {
      setResultat(await api<{ total: number; elements: Decodeur[] }>(`/api/decodeurs?${requete}&page=${page}&taille=${TAILLE}`))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [requete, page])

  useEffect(() => {
    // Petite attente pendant la frappe, pour ne pas interroger le serveur à chaque touche.
    const attente = setTimeout(charger, recherche ? 250 : 0)
    return () => clearTimeout(attente)
  }, [charger, recherche])

  function filtrer<T>(appliquer: (valeur: T) => void) {
    return (valeur: T) => {
      appliquer(valeur)
      setPage(1)
    }
  }

  const pages = resultat ? Math.max(1, Math.ceil(resultat.total / TAILLE)) : 1
  const filtre = Boolean(pdvId || etat || du || au || recherche.trim())

  return (
    <>
      <div className="titre-page">
        <h1>Décodeurs transférés</h1>
        {resultat !== null && resultat.total > 0 && (
          <div className="rangee">
            <BoutonExport chemin={`/api/exports/decodeurs.txt?${requete}`} libelle="Exporter (.txt)" />
            <BoutonExport chemin={`/api/exports/decodeurs?${requete}`} />
          </div>
        )}
      </div>
      <p className="muet">
        Les décodeurs remis aux points de vente par une commande validée. L’export .txt contient un numéro par ligne,
        pour les décodeurs affichés avec les filtres ci-dessous.
      </p>

      <div className="filtres">
        <input
          type="search"
          inputMode="numeric"
          placeholder="Rechercher un numéro"
          aria-label="Rechercher un numéro"
          value={recherche}
          onChange={(e) => filtrer(setRecherche)(e.target.value)}
        />
        <select aria-label="Point de vente" value={pdvId} onChange={(e) => filtrer(setPdvId)(e.target.value)}>
          <option value="">Tous les points de vente</option>
          {pdvs.map((p) => (
            <option key={p.id} value={p.id}>
              {p.nom}
              {p.numero ? ` (${p.numero})` : ''}
            </option>
          ))}
        </select>
        <select aria-label="État" value={etat} onChange={(e) => filtrer(setEtat)(e.target.value)}>
          <option value="">Tous les états</option>
          <option value="CHEZ_PDV">En stock chez le point de vente</option>
          <option value="VENDU">Vendus</option>
          <option value="RETIRE">Retirés</option>
        </select>
        <div className="periode">
          <label htmlFor="transferes-du">Transférés du</label>
          <input id="transferes-du" type="date" value={du} max={au || undefined} onChange={(e) => filtrer(setDu)(e.target.value)} />
          <label htmlFor="transferes-au">au</label>
          <input id="transferes-au" type="date" value={au} min={du || undefined} onChange={(e) => filtrer(setAu)(e.target.value)} />
        </div>
      </div>

      {erreur && (
        <p className="alerte" role="alert">
          {erreur}{' '}
          <button className="lien" onClick={charger}>
            Réessayer
          </button>
        </p>
      )}

      {resultat === null && !erreur && <p className="muet">Chargement…</p>}
      {resultat !== null && resultat.total === 0 && (
        <p className="muet vide">
          {filtre
            ? 'Aucun décodeur ne correspond à ces critères.'
            : 'Aucun décodeur transféré pour l’instant. Ils apparaissent ici dès qu’une commande est validée.'}
        </p>
      )}
      {resultat !== null && resultat.total > 0 && (
        <>
          <div className="tableau-defilant">
            <table className="tableau">
              <thead>
                <tr>
                  <th>Numéro</th>
                  <th>Point de vente</th>
                  <th>Commande</th>
                  <th>Transféré le</th>
                  <th>État</th>
                </tr>
              </thead>
              <tbody>
                {resultat.elements.map((d) => (
                  <tr key={d.id}>
                    <td data-libelle="Nom">
                      <code>{d.numero}</code>
                    </td>
                    <td data-libelle="Point de vente">
                      {d.pdv ? <Link to={`/points-de-vente/${d.pdv.id}`}>{d.pdv.nom}</Link> : '—'}
                    </td>
                    <td data-libelle="Commande">
                      {d.commande_id ? <Link to={`/commandes/${d.commande_id}`}>n° {d.commande_id}</Link> : '—'}
                    </td>
                    <td data-libelle="Transféré le">
                      {d.transfere_le ? formatDate.format(new Date(d.transfere_le)) : '—'}
                    </td>
                    <td data-libelle="État">
                      <span className={COULEUR[d.etat] ?? 'pastille'}>{LIBELLE_ETAT[d.etat]}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pagination">
            <span className="muet">
              {formatNombre.format(resultat.total)} décodeur{resultat.total > 1 ? 's' : ''} · page {page} sur {pages}
            </span>
            <div className="rangee">
              <button className="bouton discret petit" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Précédent
              </button>
              <button className="bouton discret petit" disabled={page >= pages} onClick={() => setPage(page + 1)}>
                Suivant
              </button>
            </div>
          </div>
        </>
      )}
    </>
  )
}
