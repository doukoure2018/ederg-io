import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { PastilleType } from '../components/StockParType'
import { Link } from 'react-router-dom'
import { api, formatDate, formatNombre, LIBELLE_ETAT, messageErreur, type Decodeur, type PointDeVente } from '../api'
import BoutonExport from '../components/BoutonExport'
import ChoixPdv from '../components/ChoixPdv'
import Modale from '../components/Modale'

const TAILLE = 50
const COULEUR: Record<string, string> = { CHEZ_PDV: 'pastille vert', VENDU: 'pastille gris', RETIRE: 'pastille ambre' }

/** Tous les décodeurs remis aux points de vente par une commande validée. */
export default function Decodeurs() {
  const [pdvs, setPdvs] = useState<PointDeVente[]>([])
  const [pdvId, setPdvId] = useState('')
  const [etat, setEtat] = useState('')
  const [type, setType] = useState('')
  const [du, setDu] = useState('')
  const [au, setAu] = useState('')
  const [recherche, setRecherche] = useState('')
  const [page, setPage] = useState(1)
  const [resultat, setResultat] = useState<{ total: number; elements: Decodeur[] } | null>(null)
  const [erreur, setErreur] = useState('')
  // Deux listes : ce qui reste à paramétrer chez Canal+, et ce qui l'a déjà été (classé à part).
  const [classes, setClasses] = useState(false)
  const [confirmation, setConfirmation] = useState(false)
  const [envoi, setEnvoi] = useState(false)
  const [message, setMessage] = useState('')
  const [aCorriger, setACorriger] = useState<Decodeur | null>(null)

  useEffect(() => {
    api<PointDeVente[]>('/api/points-de-vente')
      .then(setPdvs)
      .catch(() => undefined)
  }, [])

  // Les mêmes filtres servent à la liste et aux exports : un export contient ce que l'écran montre.
  const filtres = new URLSearchParams({ transferes: 'true', parametres: String(classes) })
  if (pdvId) filtres.set('pdv_id', pdvId)
  if (etat) filtres.set('etat', etat)
  if (type) filtres.set('type', type)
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

  async function confirmer() {
    if (!resultat) return
    setEnvoi(true)
    const params = new URLSearchParams(filtres)
    params.delete('transferes')
    params.delete('parametres')
    params.set('attendus', String(resultat.total))
    try {
      const { nombre } = await api<{ nombre: number }>(`/api/decodeurs/parametrage?${params}`, { method: 'POST' })
      setMessage(`${formatNombre.format(nombre)} décodeur(s) classé(s) comme paramétrés. Ils sont dans « Déjà paramétrés ».`)
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    } finally {
      setEnvoi(false)
      setConfirmation(false)
      setPage(1)
      charger()
    }
  }

  async function remettre(d: Decodeur) {
    try {
      await api(`/api/decodeurs/${d.id}/a-parametrer`, { method: 'POST' })
      setMessage(`${d.numero} est revenu dans la liste « À paramétrer ».`)
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
    charger()
  }

  const pages = resultat ? Math.max(1, Math.ceil(resultat.total / TAILLE)) : 1
  const filtre = Boolean(pdvId || etat || type || du || au || recherche.trim())

  return (
    <>
      <div className="titre-page">
        <h1>Décodeurs transférés</h1>
        {resultat !== null && resultat.total > 0 && (
          <div className="rangee">
            <BoutonExport chemin={`/api/exports/decodeurs.txt?${requete}`} libelle="Exporter (.txt)" />
            <BoutonExport chemin={`/api/exports/decodeurs?${requete}`} />
            {!classes && (
              <button className="bouton principal" onClick={() => setConfirmation(true)}>
                Confirmer le paramétrage
              </button>
            )}
          </div>
        )}
      </div>
      <div className="segments" role="tablist" aria-label="Liste affichée">
        {[false, true].map((c) => (
          <button
            key={String(c)}
            role="tab"
            aria-selected={classes === c}
            className={classes === c ? 'actif' : undefined}
            onClick={() => {
              setClasses(c)
              setPage(1)
              setResultat(null)
              setMessage('')
            }}
          >
            {c ? 'Déjà paramétrés' : 'À paramétrer'}
          </button>
        ))}
      </div>
      <p className="muet">
        {classes
          ? 'Les décodeurs dont le paramétrage a été confirmé. Ils ne reviennent plus dans la liste à paramétrer.'
          : 'Les décodeurs remis aux points de vente et pas encore paramétrés. Exportez le .txt (un numéro par ligne), faites le paramétrage, puis confirmez : la liste se vide et ces décodeurs sont classés à part.'}
      </p>
      {message && (
        <p className="succes" role="status">
          {message}
        </p>
      )}

      <div className="filtres">
        <input
          type="search"
          inputMode="numeric"
          placeholder="Rechercher un numéro"
          aria-label="Rechercher un numéro"
          value={recherche}
          onChange={(e) => filtrer(setRecherche)(e.target.value)}
        />
        <ChoixPdv pdvs={pdvs} valeur={pdvId} onChoisir={filtrer(setPdvId)} />
        <select aria-label="État" value={etat} onChange={(e) => filtrer(setEtat)(e.target.value)}>
          <option value="">Tous les états</option>
          <option value="CHEZ_PDV">En stock chez le point de vente</option>
          <option value="VENDU">Vendus</option>
          <option value="RETIRE">Retirés</option>
        </select>
        <select aria-label="Type de décodeur" value={type} onChange={(e) => filtrer(setType)(e.target.value)}>
          <option value="">Tous les types</option>
          <option value="SAT">Satellite</option>
          <option value="TNT">TNT</option>
          <option value="NU">Nus</option>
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
            : classes
              ? 'Aucun paramétrage confirmé pour l’instant.'
              : 'Rien à paramétrer. Les décodeurs apparaissent ici dès qu’une commande est validée.'}
        </p>
      )}
      {resultat !== null && resultat.total > 0 && (
        <>
          <div className="tableau-defilant">
            <table className="tableau">
              <thead>
                <tr>
                  <th>Numéro</th>
                  <th>Type</th>
                  <th>Point de vente</th>
                  <th>Commande</th>
                  <th>Transféré le</th>
                  <th>État</th>
                  {classes && <th>Paramétré le</th>}
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {resultat.elements.map((d) => (
                  <tr key={d.id}>
                    <td data-libelle="Nom">
                      <code>{d.numero}</code>
                    </td>
                    <td data-libelle="Type">
                      <PastilleType type={d.type} />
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
                    {classes && (
                      <td data-libelle="Paramétré le">{d.parametre_le ? formatDate.format(new Date(d.parametre_le)) : '—'}</td>
                    )}
                    <td className="actions">
                      {d.etat !== 'VENDU' && (
                        <button className="bouton discret petit" onClick={() => setACorriger(d)}>
                          Modifier
                        </button>
                      )}
                      {classes && (
                        <button className="bouton discret petit" onClick={() => remettre(d)}>
                          Remettre à paramétrer
                        </button>
                      )}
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
      {confirmation && resultat && (
        <Modale titre="Confirmer le paramétrage" onFermer={() => (envoi ? undefined : setConfirmation(false))}>
          <p>
            <strong>{formatNombre.format(resultat.total)} décodeur(s)</strong>
            {filtre ? ' (ceux qui répondent aux filtres affichés)' : ''} vont quitter cette liste et être classés dans
            « Déjà paramétrés ».
          </p>
          <p className="muet">
            Confirmez seulement après avoir exporté le fichier .txt et fait le paramétrage : ces numéros ne seront plus
            proposés à l’export de la liste à paramétrer.
          </p>
          <div className="modale-actions">
            <button className="bouton discret" disabled={envoi} onClick={() => setConfirmation(false)}>
              Annuler
            </button>
            <button className="bouton principal" disabled={envoi} onClick={confirmer}>
              {envoi ? 'Classement…' : `Classer ${formatNombre.format(resultat.total)} décodeur(s)`}
            </button>
          </div>
        </Modale>
      )}
      {aCorriger && (
        <CorrigerNumero
          decodeur={aCorriger}
          onFermer={() => setACorriger(null)}
          onCorrige={(avant, apres) => {
            setACorriger(null)
            setMessage(`Numéro corrigé : ${avant} remplacé par ${apres}. Le décodeur est dans la liste « À paramétrer ».`)
            setErreur('')
            charger()
          }}
        />
      )}
    </>
  )
}

function CorrigerNumero(props: { decodeur: Decodeur; onFermer: () => void; onCorrige: (avant: string, apres: string) => void }) {
  const { decodeur } = props
  const [numero, setNumero] = useState(decodeur.numero)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const propre = numero.replace(/\s/g, '')

  async function enregistrer(e: FormEvent) {
    e.preventDefault()
    setEnvoi(true)
    setErreur('')
    try {
      const corrige = await api<Decodeur>(`/api/decodeurs/${decodeur.id}`, { method: 'PATCH', body: { numero } })
      props.onCorrige(decodeur.numero, corrige.numero)
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre="Modifier le numéro du décodeur" onFermer={() => (envoi ? undefined : props.onFermer())}>
      <form onSubmit={enregistrer}>
        <p>
          Décodeur <code>{decodeur.numero}</code>
          {decodeur.pdv ? ` chez ${decodeur.pdv.nom}` : ''}
          {decodeur.commande_id ? `, commande n° ${decodeur.commande_id}` : ''}.
        </p>
        <label className="champ">
          Numéro correct
          <input
            value={numero}
            onChange={(e) => setNumero(e.target.value)}
            inputMode="numeric"
            autoComplete="off"
            autoFocus
            required
            style={{ fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace' }}
          />
          <span className="aide">
            {propre.length} chiffre(s) saisi(s) ; un numéro de carte en compte 14. Le point de vente et la commande ne
            changent pas, et l’ancien numéro reste dans l’historique.
          </span>
        </label>
        {propre !== decodeur.numero && propre !== '' && !/^\d{14}$/.test(propre) && (
          <p className="alerte ambre" role="status">
            Ce numéro ne fait pas 14 chiffres. Vérifiez-le avant d’enregistrer.
          </p>
        )}
        {decodeur.parametre_le && (
          <p className="alerte ambre">
            Ce décodeur est classé « déjà paramétré » avec l’ancien numéro. Après correction, il revient dans la liste
            « À paramétrer » pour que le bon numéro soit exporté.
          </p>
        )}
        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <div className="modale-actions">
          <button type="button" className="bouton discret" disabled={envoi} onClick={props.onFermer}>
            Annuler
          </button>
          <button className="bouton principal" disabled={envoi || propre === decodeur.numero || propre === ''}>
            {envoi ? 'Enregistrement…' : 'Enregistrer le numéro'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
