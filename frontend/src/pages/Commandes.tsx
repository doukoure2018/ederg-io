import Pagine from '../components/Pagination'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  api,
  COULEUR_STATUT_COMMANDE,
  formatDate,
  formatNombre,
  LIBELLE_STATUT_COMMANDE,
  messageErreur,
  type Commande,
  type Entrepot,
  type PointDeVente,
  TYPES_DECODEUR,
  type TypeDecodeur,
} from '../api'
import StockParType from '../components/StockParType'
import { useAuth } from '../auth'
import Modale from '../components/Modale'

export default function Commandes() {
  const { utilisateur } = useAuth()
  const navigate = useNavigate()
  const gestionnaire = utilisateur?.role === 'ADMIN' || utilisateur?.role === 'LOGISTIQUE'
  const [liste, setListe] = useState<Commande[] | null>(null)
  const [historique, setHistorique] = useState(false)
  const [erreur, setErreur] = useState('')
  const [creation, setCreation] = useState(false)
  // Le compte « suivi entrepôt » rattaché à un entrepôt ne reçoit que les commandes de cet entrepôt.
  const [monEntrepot, setMonEntrepot] = useState('')
  const entrepotId = utilisateur?.role === 'SUIVI_ENTREPOT' ? utilisateur.entrepot_id : null
  useEffect(() => {
    if (!entrepotId) return
    api<Entrepot[]>('/api/entrepots')
      .then((liste) => setMonEntrepot(liste.find((e) => e.id === entrepotId)?.nom ?? ''))
      .catch(() => undefined)
  }, [entrepotId])

  const charger = useCallback(async () => {
    try {
      setListe(await api<Commande[]>(`/api/commandes?ouvertes=${!historique}`))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [historique])

  useEffect(() => {
    charger()
  }, [charger])

  // Le gestionnaire d'entrepôt voit d'abord ce qu'il doit préparer ; la logistique, ce qu'elle doit valider.
  const triees = useMemo(() => {
    const premier = gestionnaire ? 'PREPAREE' : 'A_PREPARER'
    return [...(liste ?? [])].sort((a, b) => Number(b.statut === premier) - Number(a.statut === premier) || b.id - a.id)
  }, [liste, gestionnaire])

  return (
    <>
      <div className="titre-page">
        <h1>{gestionnaire ? 'Commandes' : monEntrepot ? `Commandes de ${monEntrepot}` : 'Commandes à préparer'}</h1>
        {gestionnaire && (
          <button className="bouton principal" onClick={() => setCreation(true)}>
            Nouvelle commande
          </button>
        )}
      </div>

      <div className="filtres">
        <label className="case">
          <input type="checkbox" checked={historique} onChange={(e) => setHistorique(e.target.checked)} />
          {gestionnaire ? 'Afficher aussi les commandes terminées' : 'Afficher aussi les commandes déjà traitées (validées, rejetées, annulées)'}
        </label>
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
      {liste !== null && liste.length === 0 && (
        <p className="muet vide">
          {historique
            ? 'Aucune commande.'
            : gestionnaire
              ? 'Aucune commande en cours.'
              : 'Aucune commande à préparer pour le moment. Cochez la case ci-dessus pour revoir celles déjà traitées.'}
        </p>
      )}

      {triees.length > 0 && (
        <Pagine lignes={triees}>
{(lignesPage) => (
<div className="tableau-defilant">
          <table className="tableau">
            <thead>
              <tr>
                <th>Commande</th>
                <th>Point de vente</th>
                <th>Entrepôt</th>
                <th className="nombre">Scannés</th>
                <th>État</th>
                <th>
                  <span className="sr">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {lignesPage.map((c) => (
                <tr key={c.id}>
                  <td data-libelle="Nom">
                    <Link to={`/commandes/${c.id}`}>N° {c.id}</Link>
                    <div className="muet petit-texte">{formatDate.format(new Date(c.cree_le))}</div>
                  </td>
                  <td data-libelle="Point de vente">
                    <strong>{c.pdv.nom}</strong>
                    {c.pdv.localite && <div className="muet petit-texte">{c.pdv.localite}</div>}
                  </td>
                  <td data-libelle="Entrepôt">{c.entrepot.nom}</td>
                  <td data-libelle="Scannés" className="nombre">
                    {c.scannes} / {c.quantite}
                    {(c.par_type.TNT.demandes > 0 || c.par_type.NU.demandes > 0) && (
                      <div className="petit-texte">
                        <StockParType quantites={{ SAT: c.par_type.SAT.demandes, TNT: c.par_type.TNT.demandes, NU: c.par_type.NU.demandes }} />
                      </div>
                    )}
                  </td>
                  <td data-libelle="État">
                    <span className={`pastille ${COULEUR_STATUT_COMMANDE[c.statut]}`}>
                      {LIBELLE_STATUT_COMMANDE[c.statut]}
                    </span>
                    {c.prepare_par && c.prepare_le && (
                      <div className="muet petit-texte">
                        préparée par {c.prepare_par} le {formatDate.format(new Date(c.prepare_le))}
                      </div>
                    )}
                  </td>
                  <td className="actions">
                    <Link to={`/commandes/${c.id}`} className="bouton discret petit">
                      {c.statut === 'A_PREPARER' ? 'Préparer' : c.statut === 'PREPAREE' && gestionnaire ? 'Valider' : 'Ouvrir'}
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
)}
</Pagine>
      )}

      {creation && <NouvelleCommande onFermer={() => setCreation(false)} onCreee={(id) => navigate(`/commandes/${id}`)} />}
    </>
  )
}

function NouvelleCommande(props: { onFermer: () => void; onCreee: (id: number) => void }) {
  const [pdvs, setPdvs] = useState<PointDeVente[]>([])
  const [entrepots, setEntrepots] = useState<Entrepot[]>([])
  const [recherche, setRecherche] = useState('')
  const [pdvId, setPdvId] = useState('')
  const [entrepotId, setEntrepotId] = useState('')
  const [saisie, setSaisie] = useState<Record<TypeDecodeur, string>>({ SAT: '10', TNT: '', NU: '' })
  const [commentaire, setCommentaire] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  useEffect(() => {
    Promise.all([api<PointDeVente[]>('/api/points-de-vente'), api<Entrepot[]>('/api/entrepots')])
      .then(([p, e]) => {
        setPdvs(p.filter((x) => x.actif))
        const actifs = e.filter((x) => x.actif)
        setEntrepots(actifs)
        if (actifs.length === 1) setEntrepotId(String(actifs[0].id))
      })
      .catch((e) => setErreur(messageErreur(e)))
  }, [])

  const motif = recherche.trim().toLowerCase()
  const proposes = pdvs.filter((p) => !motif || p.nom.toLowerCase().includes(motif) || (p.numero ?? '').includes(motif))
  // Le point de vente retenu est toujours celui que la liste montre en surbrillance :
  // le choix fait à la main s'il est encore dans la liste filtrée, sinon le premier proposé.
  const pdv = proposes.find((p) => String(p.id) === pdvId) ?? proposes[0]
  const entrepot = entrepots.find((e) => String(e.id) === entrepotId)
  const demandes = Object.fromEntries(TYPES_DECODEUR.map((t) => [t.cle, Number(saisie[t.cle]) || 0])) as Record<TypeDecodeur, number>
  const demande = TYPES_DECODEUR.reduce((somme, t) => somme + demandes[t.cle], 0)
  const manques = entrepot ? TYPES_DECODEUR.filter((t) => demandes[t.cle] > entrepot.par_type[t.cle].en_stock) : []

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      const commande = await api<Commande>('/api/commandes', {
        method: 'POST',
        body: {
          pdv_id: pdv?.id,
          entrepot_id: Number(entrepotId),
          quantite: demandes.SAT,
          quantite_tnt: demandes.TNT,
          quantite_nu: demandes.NU,
          commentaire: commentaire.trim() || null,
        },
      })
      props.onCreee(commande.id)
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre="Nouvelle commande" onFermer={props.onFermer} large>
      <form onSubmit={soumettre}>
        <label className="champ">
          Point de vente
          <input
            type="search"
            placeholder="Filtrer par nom ou numéro"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
            autoFocus
          />
          <select
            className="choix-pdv"
            size={5}
            value={pdv ? String(pdv.id) : ''}
            onChange={(e) => setPdvId(e.target.value)}
            required
          >
            {proposes.map((p) => (
              <option key={p.id} value={p.id}>
                {p.numero ?? 'sans n°'} — {p.nom}
                {p.localite ? ` (${p.localite})` : ''}
              </option>
            ))}
          </select>
        </label>
        {pdvs.length > 0 && !pdv && <p className="alerte ambre">Aucun point de vente ne correspond à ce filtre.</p>}
        {pdv && (
          <p className="succes">
            Stock actuel de <strong>{pdv.nom}</strong> : {formatNombre.format(pdv.stock)} décodeur{pdv.stock > 1 ? 's' : ''}
            {pdv.vendus > 0 && ` · ${formatNombre.format(pdv.vendus)} vendu${pdv.vendus > 1 ? 's' : ''}`}
          </p>
        )}

        <label className="champ">
          Entrepôt de départ
          <select value={entrepotId} onChange={(e) => setEntrepotId(e.target.value)} required>
            <option value="">Choisir…</option>
            {entrepots.map((x) => (
              <option key={x.id} value={x.id}>
                {x.nom} — {formatNombre.format(x.en_stock)} disponible{x.en_stock > 1 ? 's' : ''}
              </option>
            ))}
          </select>
        </label>
        <fieldset className="groupe-champs">
          <legend>Nombre de décodeurs, par type</legend>
          <div className="grille-types">
            {TYPES_DECODEUR.map((t) => (
              <label className="champ" key={t.cle}>
                {t.libelle}
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={500}
                  step={1}
                  value={saisie[t.cle]}
                  onChange={(e) => setSaisie({ ...saisie, [t.cle]: e.target.value })}
                  placeholder="0"
                />
                {entrepot && <span className="aide">{formatNombre.format(entrepot.par_type[t.cle].en_stock)} disponible(s)</span>}
              </label>
            ))}
          </div>
          <p className="muet petit-texte">
            Total : {formatNombre.format(demande)} décodeur(s). « Nu » : décodeur seul, pour un échange.
          </p>
        </fieldset>
        {manques.length > 0 && (
          <p className="alerte ambre">
            {manques
              .map((t) => `${t.libelle} : ${formatNombre.format(entrepot!.par_type[t.cle].en_stock)} disponible(s) pour ${formatNombre.format(demandes[t.cle])} demandé(s)`)
              .join(' ; ')}
            . La commande ne pourra pas être préparée en entier.
          </p>
        )}
        <label className="champ">
          Commentaire (facultatif)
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
          <button className="bouton principal" disabled={envoi || !pdv || demande < 1}>
            {envoi ? 'Création…' : 'Créer la commande'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
