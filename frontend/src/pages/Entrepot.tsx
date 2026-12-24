import { useGere } from '../auth'
import Pagine from '../components/Pagination'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useParams } from 'react-router-dom'
import Lien from '../components/Lien'
import { PastilleType } from '../components/StockParType'
import {
  api,
  LIBELLE_TYPE,
  TYPES_DECODEUR,
  type TypeDecodeur,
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
  const gere = useGere()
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
        <Lien to="/entrepots">← Tous les entrepôts</Lien>
      </p>
      <div className="titre-page">
        <h1>{entrepot?.nom ?? 'Entrepôt'}</h1>
        {entrepot && gere && (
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
          {TYPES_DECODEUR.map((t) => (
            <div key={t.cle}>
              <dt>{t.libelle}</dt>
              <dd>{formatNombre.format(entrepot.par_type[t.cle].en_stock)}</dd>
              <small className="muet">
                disponibles
                {entrepot.par_type[t.cle].reserves > 0 && `, + ${formatNombre.format(entrepot.par_type[t.cle].reserves)} réservés`}
              </small>
            </div>
          ))}
          <div>
            <dt>Total disponible</dt>
            <dd>{formatNombre.format(entrepot.en_stock)}</dd>
            <small className="muet">
              {entrepot.reserves > 0 ? `+ ${formatNombre.format(entrepot.reserves)} réservés pour une commande` : 'tous types confondus'}
            </small>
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
        <Pagine lignes={mouvements}>
{(lignesPage) => (
<div className="tableau-defilant">
          <table className="tableau">
            <thead>
              <tr>
                <th>Date</th>
                <th>Mouvement</th>
                <th>Type</th>
                <th className="nombre">Quantité</th>
                <th>Détail</th>
                <th>Par</th>
              </tr>
            </thead>
            <tbody>
              {lignesPage.map((m) => (
                <tr key={m.id}>
                  <td data-libelle="Date">{formatDate.format(new Date(m.cree_le))}</td>
                  <td data-libelle="Mouvement">{LIBELLE_MOUVEMENT[m.type] ?? m.type}</td>
                  <td data-libelle="Type">
                    <PastilleType type={m.type_decodeur} />
                  </td>
                  <td data-libelle="Quantité" className="nombre">
                    <span className={m.type === 'ENTREE' ? 'pastille vert' : m.type === 'RETRAIT' ? 'pastille ambre' : 'pastille gris'}>
                      {m.quantite > 0 ? '+' : '−'}
                      {formatNombre.format(Math.abs(m.quantite))}
                    </span>
                  </td>
                  <td data-libelle="Détail">
                    {m.commande_id ? <Lien to={`/commandes/${m.commande_id}`}>{m.commentaire}</Lien> : (m.commentaire ?? '—')}
                  </td>
                  <td data-libelle="Par">{m.acteur ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
)}
</Pagine>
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

/** Entrée d'une livraison (une quantité par type) ou retrait pour corriger (un type à la fois). */
function SaisieQuantite(props: {
  entrepot: EntrepotType
  retrait: boolean
  onFermer: () => void
  onTermine: (message: string) => void
}) {
  const { entrepot, retrait } = props
  const [saisie, setSaisie] = useState<Record<TypeDecodeur, string>>({ SAT: '', TNT: '', NU: '' })
  const [type, setType] = useState<TypeDecodeur>('SAT')
  const [texte, setTexte] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  const nombres = Object.fromEntries(TYPES_DECODEUR.map((t) => [t.cle, Number(saisie[t.cle]) || 0])) as Record<TypeDecodeur, number>
  const entiers = TYPES_DECODEUR.every((t) => Number.isInteger(nombres[t.cle]) && nombres[t.cle] >= 0)
  const nombre = retrait ? nombres[type] : TYPES_DECODEUR.reduce((somme, t) => somme + nombres[t.cle], 0)
  const valide = entiers && nombre >= 1
  const libres = entrepot.par_type[type].en_stock
  const trop = retrait && valide && nombre > libres
  const pluriel = nombre > 1 ? 's' : ''
  const detail = TYPES_DECODEUR.filter((t) => nombres[t.cle] > 0)
    .map((t) => `${formatNombre.format(nombres[t.cle])} ${t.cle === 'NU' && nombres.NU === 1 ? 'nu' : t.pluriel}`)
    .join(', ')

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      if (retrait) {
        await api(`/api/entrepots/${entrepot.id}/retraits`, { method: 'POST', body: { quantite: nombre, type, motif: texte } })
        props.onTermine(`${formatNombre.format(nombre)} décodeur${pluriel} ${LIBELLE_TYPE[type]} retiré${pluriel} du stock.`)
      } else {
        await api(`/api/entrepots/${entrepot.id}/entrees`, {
          method: 'POST',
          body: { quantite: nombres.SAT, quantite_tnt: nombres.TNT, quantite_nu: nombres.NU, commentaire: texte.trim() || null },
        })
        props.onTermine(`${formatNombre.format(nombre)} décodeur${pluriel} ajouté${pluriel} au stock : ${detail}.`)
      }
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={`${retrait ? 'Retirer du stock' : 'Ajouter des décodeurs'} — ${entrepot.nom}`} onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        {retrait ? (
          <>
            <label className="champ">
              Type de décodeur
              <select value={type} onChange={(e) => setType(e.target.value as TypeDecodeur)}>
                {TYPES_DECODEUR.map((t) => (
                  <option key={t.cle} value={t.cle}>
                    {t.libelle} — {formatNombre.format(entrepot.par_type[t.cle].en_stock)} disponible(s)
                  </option>
                ))}
              </select>
            </label>
            <label className="champ">
              Nombre de décodeurs à retirer
              <input
                type="number"
                inputMode="numeric"
                min={1}
                max={libres}
                step={1}
                value={saisie[type]}
                onChange={(e) => setSaisie({ ...saisie, [type]: e.target.value })}
                required
                autoFocus
              />
              <span className="aide">
                {valide && !trop
                  ? `${LIBELLE_TYPE[type]} : ${formatNombre.format(libres)} disponibles aujourd’hui, ${formatNombre.format(libres - nombre)} après.`
                  : `${LIBELLE_TYPE[type]} : ${formatNombre.format(libres)} disponibles aujourd’hui.`}
              </span>
            </label>
          </>
        ) : (
          <>
            <p className="muet">Saisissez la quantité reçue de chaque type. Laissez vide un type absent de la livraison.</p>
            <div className="grille-types">
              {TYPES_DECODEUR.map((t, i) => (
                <label className="champ" key={t.cle}>
                  {t.cle === 'NU' ? 'Décodeurs nus' : `Décodeurs ${t.libelle === 'TNT' ? 'TNT' : 'satellite'}`}
                  <input
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={100000}
                    step={1}
                    value={saisie[t.cle]}
                    onChange={(e) => setSaisie({ ...saisie, [t.cle]: e.target.value })}
                    placeholder="0"
                    autoFocus={i === 0}
                  />
                  <span className="aide">
                    {formatNombre.format(entrepot.par_type[t.cle].en_stock)} en stock
                    {nombres[t.cle] > 0 && `, ${formatNombre.format(entrepot.par_type[t.cle].en_stock + nombres[t.cle])} après`}
                  </span>
                </label>
              ))}
            </div>
            <p className="muet petit-texte">
              Un décodeur nu est un décodeur seul, remis lors d’un échange (ligne PAYECH du rapport Canal+).
            </p>
          </>
        )}
        {trop && (
          <p className="alerte ambre">
            Cet entrepôt n’a que {formatNombre.format(libres)} décodeur(s) {LIBELLE_TYPE[type]} disponible(s).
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
