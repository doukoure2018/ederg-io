import Pagine from '../components/Pagination'
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  api,
  formatDate,
  LIBELLE_ROLE,
  messageErreur,
  type Entrepot,
  type Role,
  type Utilisateur,
  type UtilisateurAvecMotDePasse,
} from '../api'
import { useAuth } from '../auth'
import Modale from '../components/Modale'

const ROLES = Object.keys(LIBELLE_ROLE) as Role[]
const AIDE_ROLE: Record<Role, string> = {
  ADMIN: 'Tous les droits, y compris la gestion des comptes.',
  LOGISTIQUE: 'Entrepôts, commandes, décodeurs transférés, points de vente, import des rapports, traitement des écarts.',
  COMMERCIAL: 'Saisit les objectifs du mois, importe les rapports, suit les points de vente. Ne voit pas les commandes.',
  SUIVI_ENTREPOT: 'Prépare les commandes de son entrepôt (scan des décodeurs) et voit celles qu’il a déjà traitées ; lit le tableau de bord, les écarts, les performances et le suivi mensuel.',
}

type Dialogue =
  | { type: 'creation' }
  | { type: 'edition'; utilisateur: Utilisateur }
  | { type: 'reinitialisation'; utilisateur: Utilisateur }
  | { type: 'mot-de-passe'; resultat: UtilisateurAvecMotDePasse; creation: boolean }

export default function Utilisateurs() {
  const { utilisateur: moi } = useAuth()
  const [liste, setListe] = useState<Utilisateur[] | null>(null)
  const [erreur, setErreur] = useState('')
  const [recherche, setRecherche] = useState('')
  const [role, setRole] = useState<Role | ''>('')
  const [inactifs, setInactifs] = useState(false)
  const [dialogue, setDialogue] = useState<Dialogue | null>(null)

  const charger = useCallback(async () => {
    try {
      setListe(await api<Utilisateur[]>('/api/utilisateurs'))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [])

  useEffect(() => {
    charger()
  }, [charger])

  const visibles = useMemo(() => {
    const motif = recherche.trim().toLowerCase()
    return (liste ?? []).filter(
      (u) =>
        (inactifs || u.actif) &&
        (!role || u.role === role) &&
        (!motif ||
          u.nom.toLowerCase().includes(motif) ||
          u.identifiant.includes(motif) ||
          (u.telephone ?? '').includes(motif)),
    )
  }, [liste, recherche, role, inactifs])

  const nbInactifs = (liste ?? []).filter((u) => !u.actif).length

  // Pour nommer l'entrepôt d'un compte « suivi entrepôt » et le proposer dans le formulaire.
  const [entrepots, setEntrepots] = useState<Entrepot[]>([])
  useEffect(() => {
    api<Entrepot[]>('/api/entrepots')
      .then(setEntrepots)
      .catch(() => setEntrepots([]))
  }, [])

  return (
    <>
      <div className="titre-page">
        <h1>Utilisateurs</h1>
        <button className="bouton principal" onClick={() => setDialogue({ type: 'creation' })}>
          Nouvel utilisateur
        </button>
      </div>

      <div className="filtres">
        <input
          type="search"
          placeholder="Rechercher un nom, un identifiant, un téléphone"
          aria-label="Rechercher"
          value={recherche}
          onChange={(e) => setRecherche(e.target.value)}
        />
        <select aria-label="Profil" value={role} onChange={(e) => setRole(e.target.value as Role | '')}>
          <option value="">Tous les profils</option>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {LIBELLE_ROLE[r]}
            </option>
          ))}
        </select>
        <label className="case">
          <input type="checkbox" checked={inactifs} onChange={(e) => setInactifs(e.target.checked)} />
          Afficher les comptes désactivés ({nbInactifs})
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

      {liste !== null && visibles.length === 0 && (
        <p className="muet vide">Aucun compte ne correspond à ces critères.</p>
      )}

      {visibles.length > 0 && (
        <Pagine lignes={visibles}>
{(lignesPage) => (
<div className="tableau-defilant">
          <table className="tableau">
            <thead>
              <tr>
                <th>Nom</th>
                <th>Identifiant</th>
                <th>Profil</th>
                <th>État</th>
                <th>Dernière connexion</th>
                <th>
                  <span className="sr">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {lignesPage.map((u) => (
                <tr key={u.id} className={u.actif ? '' : 'inactif'}>
                  <td data-libelle="Nom">
                    <strong>{u.nom}</strong>
                    {u.id === moi?.id && <span className="muet"> (vous)</span>}
                    {u.telephone && <div className="muet petit-texte">{u.telephone}</div>}
                  </td>
                  <td data-libelle="Identifiant">
                    <code>{u.identifiant}</code>
                  </td>
                  <td data-libelle="Profil">
                    {LIBELLE_ROLE[u.role]}
                    {u.role === 'SUIVI_ENTREPOT' && (
                      <div className="muet petit-texte">{entrepots.find((e) => e.id === u.entrepot_id)?.nom ?? 'Tous les entrepôts'}</div>
                    )}
                  </td>
                  <td data-libelle="État">
                    {!u.actif ? (
                      <span className="pastille gris">Désactivé</span>
                    ) : u.doit_changer_mot_de_passe ? (
                      <span className="pastille ambre">Code temporaire</span>
                    ) : (
                      <span className="pastille vert">Actif</span>
                    )}
                  </td>
                  <td data-libelle="Dernière connexion">
                    {u.derniere_connexion ? formatDate.format(new Date(u.derniere_connexion)) : 'Jamais'}
                  </td>
                  <td className="actions">
                    <button
                      className="bouton discret petit"
                      onClick={() => setDialogue({ type: 'edition', utilisateur: u })}
                    >
                      Modifier
                    </button>
                    {u.id !== moi?.id && (
                      <button
                        className="bouton discret petit"
                        onClick={() => setDialogue({ type: 'reinitialisation', utilisateur: u })}
                      >
                        Réinitialiser le mot de passe
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
)}
</Pagine>
      )}

      {dialogue?.type === 'creation' && (
        <Formulaire
          entrepots={entrepots}
          onFermer={() => setDialogue(null)}
          onCree={(resultat) => {
            setDialogue({ type: 'mot-de-passe', resultat, creation: true })
            charger()
          }}
          onModifie={() => {}}
        />
      )}
      {dialogue?.type === 'edition' && (
        <Formulaire
          entrepots={entrepots}
          utilisateur={dialogue.utilisateur}
          estMoi={dialogue.utilisateur.id === moi?.id}
          onFermer={() => setDialogue(null)}
          onCree={() => {}}
          onModifie={() => {
            setDialogue(null)
            charger()
          }}
        />
      )}
      {dialogue?.type === 'reinitialisation' && (
        <Reinitialisation
          utilisateur={dialogue.utilisateur}
          onFermer={() => setDialogue(null)}
          onFait={(resultat) => {
            setDialogue({ type: 'mot-de-passe', resultat, creation: false })
            charger()
          }}
        />
      )}
      {dialogue?.type === 'mot-de-passe' && (
        <MotDePasseTemporaire
          resultat={dialogue.resultat}
          creation={dialogue.creation}
          onFermer={() => setDialogue(null)}
        />
      )}
    </>
  )
}

function Formulaire(props: {
  utilisateur?: Utilisateur
  entrepots: Entrepot[]
  estMoi?: boolean
  onFermer: () => void
  onCree: (r: UtilisateurAvecMotDePasse) => void
  onModifie: () => void
}) {
  const { utilisateur, estMoi = false } = props
  const [identifiant, setIdentifiant] = useState(utilisateur?.identifiant ?? '')
  const [nom, setNom] = useState(utilisateur?.nom ?? '')
  const [telephone, setTelephone] = useState(utilisateur?.telephone ?? '')
  const [role, setRole] = useState<Role>(utilisateur?.role ?? 'LOGISTIQUE')
  const [actif, setActif] = useState(utilisateur?.actif ?? true)
  const [entrepot, setEntrepot] = useState(utilisateur?.entrepot_id ? String(utilisateur.entrepot_id) : '')
  const entrepotId = role === 'SUIVI_ENTREPOT' && entrepot ? Number(entrepot) : null
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      if (utilisateur) {
        await api(`/api/utilisateurs/${utilisateur.id}`, {
          method: 'PATCH',
          // Son propre profil et son propre état ne sont pas modifiables : on ne les envoie pas.
          body: { nom, telephone: telephone || null, ...(estMoi ? {} : { role, actif, entrepot_id: entrepotId }) },
        })
        props.onModifie()
      } else {
        props.onCree(
          await api<UtilisateurAvecMotDePasse>('/api/utilisateurs', {
            method: 'POST',
            body: { identifiant, nom, telephone: telephone || null, role, entrepot_id: entrepotId },
          }),
        )
      }
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={utilisateur ? 'Modifier le compte' : 'Nouvel utilisateur'} onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        <label className="champ">
          Nom complet
          <input value={nom} onChange={(e) => setNom(e.target.value)} minLength={2} maxLength={120} required autoFocus />
        </label>
        <label className="champ">
          Identifiant de connexion
          <input
            value={identifiant}
            onChange={(e) => setIdentifiant(e.target.value)}
            disabled={!!utilisateur}
            autoCapitalize="none"
            autoCorrect="off"
            placeholder="ex. mamadou.sow"
            required
          />
          {!utilisateur && (
            <span className="aide">3 à 50 caractères : lettres sans accent, chiffres, point, tiret. Non modifiable ensuite.</span>
          )}
        </label>
        <label className="champ">
          Téléphone (facultatif)
          <input type="tel" value={telephone} onChange={(e) => setTelephone(e.target.value)} maxLength={30} />
        </label>
        <label className="champ">
          Profil
          <select value={role} onChange={(e) => setRole(e.target.value as Role)} disabled={estMoi}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {LIBELLE_ROLE[r]}
              </option>
            ))}
          </select>
          <span className="aide">{AIDE_ROLE[role]}</span>
          {estMoi && <span className="aide">Vous ne pouvez pas modifier votre propre profil.</span>}
        </label>
        {role === 'SUIVI_ENTREPOT' && (
          <label className="champ">
            Entrepôt
            <select value={entrepot} onChange={(e) => setEntrepot(e.target.value)}>
              <option value="">Tous les entrepôts</option>
              {props.entrepots
                .filter((e) => e.actif || String(e.id) === entrepot)
                .map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.nom}
                  </option>
                ))}
            </select>
            <span className="aide">
              Rattaché à un entrepôt, ce compte ne voit et ne prépare que les commandes de cet entrepôt, en cours comme
              terminées.
            </span>
          </label>
        )}
        {utilisateur && !estMoi && (
          <label className="case">
            <input type="checkbox" checked={actif} onChange={(e) => setActif(e.target.checked)} />
            Compte actif
          </label>
        )}
        {utilisateur && !estMoi && utilisateur.actif && !actif && (
          <p className="aide">Ce compte sera déconnecté immédiatement et ne pourra plus se connecter.</p>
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
          <button className="bouton principal" disabled={envoi}>
            {envoi ? 'Enregistrement…' : utilisateur ? 'Enregistrer' : 'Créer le compte'}
          </button>
        </div>
      </form>
    </Modale>
  )
}

function Reinitialisation(props: {
  utilisateur: Utilisateur
  onFermer: () => void
  onFait: (r: UtilisateurAvecMotDePasse) => void
}) {
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function confirmer() {
    setErreur('')
    setEnvoi(true)
    try {
      props.onFait(
        await api<UtilisateurAvecMotDePasse>(
          `/api/utilisateurs/${props.utilisateur.id}/reinitialiser-mot-de-passe`,
          { method: 'POST' },
        ),
      )
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre="Réinitialiser le mot de passe" onFermer={props.onFermer}>
      <p>
        Un nouveau code temporaire à 6 chiffres sera généré pour <strong>{props.utilisateur.nom}</strong>. Son mot de passe
        actuel ne fonctionnera plus et ses appareils seront déconnectés.
      </p>
      {erreur && (
        <p className="alerte" role="alert">
          {erreur}
        </p>
      )}
      <div className="modale-actions">
        <button className="bouton discret" onClick={props.onFermer}>
          Annuler
        </button>
        <button className="bouton principal" onClick={confirmer} disabled={envoi}>
          {envoi ? 'Réinitialisation…' : 'Réinitialiser'}
        </button>
      </div>
    </Modale>
  )
}

function MotDePasseTemporaire(props: {
  resultat: UtilisateurAvecMotDePasse
  creation: boolean
  onFermer: () => void
}) {
  const { utilisateur, mot_de_passe_temporaire: motDePasse } = props.resultat
  const [copie, setCopie] = useState(false)

  async function copier() {
    try {
      await navigator.clipboard.writeText(motDePasse)
      setCopie(true)
    } catch {
      setCopie(false)
    }
  }

  return (
    <Modale titre={props.creation ? 'Compte créé' : 'Mot de passe réinitialisé'} onFermer={props.onFermer}>
      <p>
        Transmettez ces informations à <strong>{utilisateur.nom}</strong>. Il se connecte avec ce code, puis choisit son propre mot de passe.
       
      </p>
      <dl className="secret">
        <dt>Identifiant</dt>
        <dd>
          <code>{utilisateur.identifiant}</code>
        </dd>
        <dt>Code temporaire (6 chiffres)</dt>
        <dd>
          <code>{motDePasse}</code>
        </dd>
      </dl>
      <p className="alerte ambre">Ce code ne sera plus affiché après la fermeture de cette fenêtre.</p>
      <div className="modale-actions">
        <button className="bouton discret" onClick={copier}>
          {copie ? 'Copié' : 'Copier le code'}
        </button>
        <button className="bouton principal" onClick={props.onFermer}>
          J’ai noté le code
        </button>
      </div>
    </Modale>
  )
}
