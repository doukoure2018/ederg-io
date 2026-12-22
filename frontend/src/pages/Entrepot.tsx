import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  api,
  formatDate,
  formatNombre,
  messageErreur,
  type Entrepot as EntrepotType,
  type MouvementEntrepot,
} from '../api'
import Modale from '../components/Modale'

const LIBELLE_MOUVEMENT: Record<string, string> = {
  ENTREE: 'Entrée en stock',
  RETRAIT: 'Retrait du stock',
  SORTIE: 'Envoi à un point de vente',
}

export default function Entrepot() {
  const { id } = useParams()
  const [entrepot, setEntrepot] = useState<EntrepotType | null>(null)
  const [mouvements, setMouvements] = useState<MouvementEntrepot[] | null>(null)
  const [erreur, setErreur] = useState('')
  const [message, setMessage] = useState('')
  const [dialogue, setDialogue] = useState<'entree' | 'retrait' | null>(null)

  const charger = useCallback(async () => {
    try {
      const [e, m] = await Promise.all([
        api<EntrepotType>(`/api/entrepots/${id}`),
        api<MouvementEntrepot[]>(`/api/entrepots/${id}/mouvements`),
      ])
      setEntrepot(e)
      setMouvements(m)
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [id])

  useEffect(() => {
    charger()
  }, [charger])

  function termine(texte: string) {
    setDialogue(null)
    setMessage(texte)
    charger()
  }

  return (
    <>
      <p className="fil">
        <Link to="/entrepots">← Tous les entrepôts</Link>
      </p>
      <div className="titre-page">
        <h1>{entrepot?.nom ?? 'Entrepôt'}</h1>
        {entrepot && (
          <div className="rangee">
            {entrepot.en_stock > 0 && (
              <button className="bouton discret" onClick={() => setDialogue('retrait')}>
                Retirer du stock
              </button>
            )}
            {entrepot.actif && (
              <button className="bouton principal" onClick={() => setDialogue('entree')}>
                Ajouter des décodeurs
              </button>
            )}
          </div>
        )}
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

      <h2>Mouvements du stock</h2>
      {mouvements === null ? (
        !erreur && <p className="muet">Chargement…</p>
      ) : mouvements.length === 0 ? (
        <p className="muet">
          Aucun mouvement pour l’instant. Saisissez le nombre de décodeurs reçus avec « Ajouter des décodeurs ».
        </p>
      ) : (
        <div className="tableau-defilant">
          <table className="tableau">
            <thead>
              <tr>
                <th>Date</th>
                <th>Mouvement</th>
                <th className="nombre">Quantité</th>
                <th>Détail</th>
                <th>Par</th>
              </tr>
            </thead>
            <tbody>
              {mouvements.map((m) => (
                <tr key={m.id}>
                  <td data-libelle="Date">{formatDate.format(new Date(m.cree_le))}</td>
                  <td data-libelle="Mouvement">{LIBELLE_MOUVEMENT[m.type] ?? m.type}</td>
                  <td data-libelle="Quantité" className="nombre">
                    <span className={m.type === 'ENTREE' ? 'pastille vert' : m.type === 'RETRAIT' ? 'pastille ambre' : 'pastille gris'}>
                      {m.quantite > 0 ? '+' : '−'}
                      {formatNombre.format(Math.abs(m.quantite))}
                    </span>
                  </td>
                  <td data-libelle="Détail">
                    {m.commande_id ? <Link to={`/commandes/${m.commande_id}`}>{m.commentaire}</Link> : (m.commentaire ?? '—')}
                  </td>
                  <td data-libelle="Par">{m.acteur ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {mouvements && mouvements.length === 300 && (
        <p className="muet petit-texte">Seuls les 300 mouvements les plus récents sont affichés.</p>
      )}

      {dialogue && entrepot && (
        <SaisieQuantite
          entrepot={entrepot}
          retrait={dialogue === 'retrait'}
          onFermer={() => setDialogue(null)}
          onTermine={termine}
        />
      )}
    </>
  )
}

/** Entrée d'une livraison, ou retrait pour corriger : dans les deux cas on saisit un nombre. */
function SaisieQuantite(props: {
  entrepot: EntrepotType
  retrait: boolean
  onFermer: () => void
  onTermine: (message: string) => void
}) {
  const { entrepot, retrait } = props
  const [quantite, setQuantite] = useState('')
  const [texte, setTexte] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  const nombre = Number(quantite)
  const valide = Number.isInteger(nombre) && nombre >= 1
  const trop = retrait && valide && nombre > entrepot.en_stock
  const apres = valide ? entrepot.en_stock + (retrait ? -nombre : nombre) : null
  const pluriel = nombre > 1 ? 's' : ''

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      if (retrait) {
        await api(`/api/entrepots/${entrepot.id}/retraits`, { method: 'POST', body: { quantite: nombre, motif: texte } })
        props.onTermine(`${formatNombre.format(nombre)} décodeur${pluriel} retiré${pluriel} du stock.`)
      } else {
        await api(`/api/entrepots/${entrepot.id}/entrees`, {
          method: 'POST',
          body: { quantite: nombre, commentaire: texte.trim() || null },
        })
        props.onTermine(`${formatNombre.format(nombre)} décodeur${pluriel} ajouté${pluriel} au stock.`)
      }
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={`${retrait ? 'Retirer du stock' : 'Ajouter des décodeurs'} — ${entrepot.nom}`} onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        <label className="champ">
          {retrait ? 'Nombre de décodeurs à retirer' : 'Nombre de décodeurs reçus'}
          <input
            type="number"
            inputMode="numeric"
            min={1}
            max={retrait ? entrepot.en_stock : 100000}
            step={1}
            value={quantite}
            onChange={(e) => setQuantite(e.target.value)}
            required
            autoFocus
          />
          <span className="aide">
            {apres !== null && !trop
              ? `Disponibles : ${formatNombre.format(entrepot.en_stock)} aujourd’hui, ${formatNombre.format(apres)} après.`
              : `Disponibles aujourd’hui : ${formatNombre.format(entrepot.en_stock)}.`}
          </span>
        </label>
        {trop && (
          <p className="alerte ambre">
            Cet entrepôt n’a que {formatNombre.format(entrepot.en_stock)} décodeur{entrepot.en_stock > 1 ? 's' : ''}{' '}
            disponible{entrepot.en_stock > 1 ? 's' : ''}.
          </p>
        )}
        <label className="champ">
          {retrait ? 'Motif' : 'Référence de la livraison (facultatif)'}
          <input
            type="text"
            maxLength={255}
            minLength={retrait ? 3 : undefined}
            value={texte}
            onChange={(e) => setTexte(e.target.value)}
            placeholder={retrait ? 'ex. erreur de saisie, cassé, perdu' : 'ex. bon de livraison n° 4512'}
            required={retrait}
          />
        </label>
        {!retrait && (
          <p className="muet petit-texte">
            Les numéros des décodeurs ne sont pas saisis ici : ils sont scannés au moment de préparer une commande.
          </p>
        )}
        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <div className="modale-actions">
          <button type="button" className="bouton discret" onClick={props.onFermer}>
            Annuler
          </button>
          <button className="bouton principal" disabled={envoi || !valide || trop || (retrait && texte.trim().length < 3)}>
            {envoi ? 'Enregistrement…' : retrait ? 'Retirer' : 'Ajouter au stock'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
