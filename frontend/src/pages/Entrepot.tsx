import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  api,
  formatDate,
  formatNombre,
  LIBELLE_ETAT,
  messageErreur,
  type Decodeur,
  type EntreeBilan,
  type Entrepot as EntrepotType,
  type Mouvement,
} from '../api'
import BoutonExport from '../components/BoutonExport'
import Modale from '../components/Modale'

const TAILLE = 50
const MAX_LIGNES = 5000
const LIBELLE_MOUVEMENT: Record<string, string> = { ENTREE: 'Entrée en entrepôt', RETRAIT: 'Retrait du stock' }

type Dialogue = { type: 'entree' } | { type: 'retrait'; decodeur: Decodeur } | { type: 'historique'; decodeur: Decodeur }

export default function Entrepot() {
  const { id } = useParams()
  const [entrepot, setEntrepot] = useState<EntrepotType | null>(null)
  const [page, setPage] = useState(1)
  const [recherche, setRecherche] = useState('')
  const [resultat, setResultat] = useState<{ total: number; elements: Decodeur[] } | null>(null)
  const [erreur, setErreur] = useState('')
  const [message, setMessage] = useState('')
  const [dialogue, setDialogue] = useState<Dialogue | null>(null)

  const charger = useCallback(async () => {
    try {
      const parametres = new URLSearchParams({ entrepot_id: String(id), page: String(page), taille: String(TAILLE) })
      if (recherche.trim()) parametres.set('recherche', recherche.trim())
      const [e, decodeurs] = await Promise.all([
        api<EntrepotType>(`/api/entrepots/${id}`),
        api<{ total: number; elements: Decodeur[] }>(`/api/decodeurs?${parametres}`),
      ])
      setEntrepot(e)
      setResultat(decodeurs)
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [id, page, recherche])

  useEffect(() => {
    // Petite attente pendant la frappe, pour ne pas interroger le serveur à chaque touche.
    const attente = setTimeout(charger, recherche ? 250 : 0)
    return () => clearTimeout(attente)
  }, [charger, recherche])

  const pages = resultat ? Math.max(1, Math.ceil(resultat.total / TAILLE)) : 1
  const avecCarte = resultat?.elements.some((d) => d.numero_carte) ?? false

  return (
    <>
      <p className="fil">
        <Link to="/entrepots">← Tous les entrepôts</Link>
      </p>
      <div className="titre-page">
        <h1>{entrepot?.nom ?? 'Entrepôt'}</h1>
        <div className="rangee">
          <BoutonExport chemin={`/api/exports/decodeurs?entrepot_id=${id}`} />
          {entrepot?.actif && (
            <button className="bouton principal" onClick={() => setDialogue({ type: 'entree' })}>
              Ajouter des décodeurs
            </button>
          )}
        </div>
      </div>

      {entrepot && (
        <dl className="chiffres">
          <div>
            <dt>Disponibles</dt>
            <dd>{formatNombre.format(entrepot.en_stock)}</dd>
          </div>
          <div>
            <dt>Réservés pour une commande</dt>
            <dd>{formatNombre.format(entrepot.reserves)}</dd>
          </div>
          {entrepot.localite && (
            <div>
              <dt>Localité</dt>
              <dd>{entrepot.localite}</dd>
            </div>
          )}
        </dl>
      )}
      {entrepot && !entrepot.actif && <p className="alerte ambre">Cet entrepôt est désactivé.</p>}

      {message && (
        <p className="succes" role="status">
          {message}
        </p>
      )}
      {erreur && (
        <p className="alerte" role="alert">
          {erreur}{' '}
          <button className="lien" onClick={charger}>
            Réessayer
          </button>
        </p>
      )}

      <div className="filtres">
        <input
          type="search"
          inputMode="numeric"
          placeholder="Rechercher un numéro"
          aria-label="Rechercher un numéro"
          value={recherche}
          onChange={(e) => {
            setRecherche(e.target.value)
            setPage(1)
          }}
        />
      </div>

      {resultat === null && !erreur && <p className="muet">Chargement…</p>}
      {resultat !== null && resultat.total === 0 && (
        <p className="muet vide">
          {recherche.trim()
            ? 'Aucun décodeur de cet entrepôt ne porte ce numéro.'
            : 'Cet entrepôt ne contient encore aucun décodeur.'}
        </p>
      )}

      {resultat !== null && resultat.total > 0 && (
        <>
          <div className="tableau-defilant">
            <table className="tableau">
              <thead>
                <tr>
                  <th>Numéro</th>
                  {avecCarte && <th>N° de carte</th>}
                  <th>État</th>
                  <th>Entré le</th>
                  <th>
                    <span className="sr">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {resultat.elements.map((d) => (
                  <tr key={d.id}>
                    <td data-libelle="Nom">
                      <code>{d.numero}</code>
                    </td>
                    {avecCarte && (
                      <td data-libelle="N° de carte">{d.numero_carte ? <code>{d.numero_carte}</code> : '—'}</td>
                    )}
                    <td data-libelle="État">
                      <span className={d.etat === 'EN_ENTREPOT' ? 'pastille vert' : 'pastille ambre'}>
                        {LIBELLE_ETAT[d.etat]}
                      </span>
                    </td>
                    <td data-libelle="Entré le">{formatDate.format(new Date(d.cree_le))}</td>
                    <td className="actions">
                      <button
                        className="bouton discret petit"
                        onClick={() => setDialogue({ type: 'historique', decodeur: d })}
                      >
                        Historique
                      </button>
                      {d.etat === 'EN_ENTREPOT' && (
                        <button
                          className="bouton discret petit"
                          onClick={() => setDialogue({ type: 'retrait', decodeur: d })}
                        >
                          Retirer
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

      {dialogue?.type === 'entree' && entrepot && (
        <EntreeStock
          entrepot={entrepot}
          onFermer={() => setDialogue(null)}
          onEnregistre={(nombre) => {
            setDialogue(null)
            setMessage(`${formatNombre.format(nombre)} décodeur${nombre > 1 ? 's' : ''} ajouté${nombre > 1 ? 's' : ''} au stock.`)
            setPage(1)
            charger()
          }}
        />
      )}
      {dialogue?.type === 'retrait' && (
        <RetraitDecodeur
          decodeur={dialogue.decodeur}
          onFermer={() => setDialogue(null)}
          onRetire={() => {
            setMessage(`Le décodeur ${dialogue.decodeur.numero} a été retiré du stock.`)
            setDialogue(null)
            charger()
          }}
        />
      )}
      {dialogue?.type === 'historique' && (
        <Historique decodeur={dialogue.decodeur} onFermer={() => setDialogue(null)} />
      )}
    </>
  )
}

/** Une ligne par décodeur ; une seconde colonne (tabulation ou point-virgule) donne le numéro de carte. */
function lireSaisie(texte: string) {
  return texte
    .split(/\r?\n/)
    .map((ligne) => ligne.trim())
    .filter(Boolean)
    .map((ligne) => {
      const [numero, carte] = ligne.split(/[\t;]/).map((c) => c.trim())
      return { numero, numero_carte: carte || null }
    })
}

function EntreeStock(props: { entrepot: EntrepotType; onFermer: () => void; onEnregistre: (nombre: number) => void }) {
  const [texte, setTexte] = useState('')
  const [commentaire, setCommentaire] = useState('')
  const [bilan, setBilan] = useState<EntreeBilan | null>(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  const lignes = lireSaisie(texte)

  async function envoyer(simulation: boolean) {
    setErreur('')
    setEnvoi(true)
    try {
      const reponse = await api<EntreeBilan>(`/api/entrepots/${props.entrepot.id}/entrees`, {
        method: 'POST',
        body: { lignes, commentaire: commentaire.trim() || null, simulation },
      })
      if (simulation) setBilan(reponse)
      else props.onEnregistre(reponse.acceptes)
    } catch (err) {
      setErreur(messageErreur(err))
    } finally {
      setEnvoi(false)
    }
  }

  function verifier(e: FormEvent) {
    e.preventDefault()
    if (lignes.length > MAX_LIGNES) {
      setErreur(`Au plus ${formatNombre.format(MAX_LIGNES)} décodeurs par saisie. Découpez la liste en plusieurs fois.`)
      return
    }
    envoyer(true)
  }

  async function chargerFichier(fichier: File | undefined) {
    if (fichier) setTexte(await fichier.text())
  }

  return (
    <Modale titre={`Ajouter des décodeurs — ${props.entrepot.nom}`} onFermer={props.onFermer} large>
      {bilan === null ? (
        <form onSubmit={verifier}>
          <label className="champ">
            Numéros des décodeurs
            <textarea
              value={texte}
              onChange={(e) => setTexte(e.target.value)}
              placeholder={'24410099694449\n24520093038891'}
              spellCheck={false}
              autoFocus
              required
            />
            <span className="aide">
              Un numéro par ligne. Vous pouvez coller une colonne copiée depuis Excel.{' '}
              {lignes.length > 0 && <strong>{formatNombre.format(lignes.length)} ligne(s) saisie(s).</strong>}
            </span>
          </label>
          <label className="champ">
            Ou charger un fichier texte (.txt, .csv)
            <input type="file" accept=".txt,.csv,text/plain,text/csv" onChange={(e) => chargerFichier(e.target.files?.[0])} />
          </label>
          <label className="champ">
            Référence de la livraison (facultatif)
            <input value={commentaire} onChange={(e) => setCommentaire(e.target.value)} maxLength={255} />
          </label>
          {erreur && (
            <p className="alerte" role="alert">
              {erreur}
            </p>
          )}
          <div className="modale-actions">
            <button type="button" className="bouton discret" onClick={props.onFermer}>
              Annuler
            </button>
            <button className="bouton principal" disabled={envoi || lignes.length === 0}>
              {envoi ? 'Vérification…' : 'Vérifier'}
            </button>
          </div>
        </form>
      ) : (
        <>
          <p>
            <strong>
              {formatNombre.format(bilan.acceptes)} décodeur{bilan.acceptes > 1 ? 's' : ''}
            </strong>{' '}
            {bilan.acceptes > 1 ? 'sont prêts' : 'est prêt'} à être enregistré{bilan.acceptes > 1 ? 's' : ''}. Rien n’est
            encore écrit.
          </p>
          {bilan.rejets.length > 0 && (
            <>
              <p className="alerte ambre">
                {formatNombre.format(bilan.rejets.length)} ligne{bilan.rejets.length > 1 ? 's' : ''} ne{' '}
                {bilan.rejets.length > 1 ? 'seront' : 'sera'} pas enregistrée{bilan.rejets.length > 1 ? 's' : ''} :
              </p>
              <ul className="liste-bilan">
                {bilan.rejets.map((r) => (
                  <li key={r.ligne}>
                    Ligne {r.ligne} · <code>{r.numero}</code>
                    <div className="muet">{r.motif}</div>
                  </li>
                ))}
              </ul>
            </>
          )}
          {erreur && (
            <p className="alerte" role="alert">
              {erreur}
            </p>
          )}
          <div className="modale-actions">
            <button className="bouton discret" onClick={() => setBilan(null)}>
              Corriger la saisie
            </button>
            <button className="bouton principal" disabled={envoi || bilan.acceptes === 0} onClick={() => envoyer(false)}>
              {envoi
                ? 'Enregistrement…'
                : `Enregistrer ${formatNombre.format(bilan.acceptes)} décodeur${bilan.acceptes > 1 ? 's' : ''}`}
            </button>
          </div>
        </>
      )}
    </Modale>
  )
}

function RetraitDecodeur(props: { decodeur: Decodeur; onFermer: () => void; onRetire: () => void }) {
  const [motif, setMotif] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      await api(`/api/decodeurs/${props.decodeur.id}/retirer`, { method: 'POST', body: { motif } })
      props.onRetire()
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre="Retirer du stock" onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        <p>
          Le décodeur <code>{props.decodeur.numero}</code> ne comptera plus dans le stock. Son historique est conservé, et
          il pourra être ressaisi plus tard.
        </p>
        <label className="champ">
          Motif
          <input
            value={motif}
            onChange={(e) => setMotif(e.target.value)}
            placeholder="ex. saisi par erreur, cassé, perdu"
            minLength={3}
            maxLength={255}
            required
            autoFocus
          />
        </label>
        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <div className="modale-actions">
          <button type="button" className="bouton discret" onClick={props.onFermer}>
            Annuler
          </button>
          <button className="bouton principal" disabled={envoi}>
            {envoi ? 'Retrait…' : 'Retirer du stock'}
          </button>
        </div>
      </form>
    </Modale>
  )
}

function Historique(props: { decodeur: Decodeur; onFermer: () => void }) {
  const [mouvements, setMouvements] = useState<Mouvement[] | null>(null)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    api<Mouvement[]>(`/api/decodeurs/${props.decodeur.id}/mouvements`)
      .then(setMouvements)
      .catch((e) => setErreur(messageErreur(e)))
  }, [props.decodeur.id])

  return (
    <Modale titre={`Historique — ${props.decodeur.numero}`} onFermer={props.onFermer}>
      {erreur && (
        <p className="alerte" role="alert">
          {erreur}
        </p>
      )}
      {mouvements === null && !erreur && <p className="muet">Chargement…</p>}
      {mouvements !== null && (
        <ul className="historique">
          {mouvements.map((m) => (
            <li key={m.id}>
              <strong>{LIBELLE_MOUVEMENT[m.type] ?? m.type}</strong>
              {m.entrepot && <> · {m.entrepot}</>}
              {m.pdv && <> · {m.pdv}</>}
              <div className="muet petit-texte">
                {formatDate.format(new Date(m.cree_le))}
                {m.acteur && <> par {m.acteur}</>}
                {m.commentaire && <> — {m.commentaire}</>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Modale>
  )
}
