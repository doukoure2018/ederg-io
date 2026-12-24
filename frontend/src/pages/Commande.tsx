import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  api,
  COULEUR_STATUT_COMMANDE,
  formatDate,
  LIBELLE_STATUT_COMMANDE,
  messageErreur,
  type Commande as CommandeType,
  TYPES_DECODEUR,
} from '../api'
import { PastilleType } from '../components/StockParType'
import { useAuth } from '../auth'
import Camera, { cameraDisponible, lirePhoto, reduirePhoto } from '../components/Camera'
import Modale from '../components/Modale'

export default function Commande() {
  const { id } = useParams()
  const { utilisateur } = useAuth()
  const gestionnaire = utilisateur?.role === 'ADMIN' || utilisateur?.role === 'LOGISTIQUE'
  const [commande, setCommande] = useState<CommandeType | null>(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const [annulation, setAnnulation] = useState(false)

  const charger = useCallback(async () => {
    try {
      setCommande(await api<CommandeType>(`/api/commandes/${id}`))
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [id])

  useEffect(() => {
    charger()
  }, [charger])

  async function action(chemin: string) {
    setErreur('')
    setEnvoi(true)
    try {
      setCommande(await api<CommandeType>(`/api/commandes/${id}/${chemin}`, { method: 'POST' }))
    } catch (e) {
      setErreur(messageErreur(e))
      charger()
    } finally {
      setEnvoi(false)
    }
  }

  if (!commande) {
    return (
      <>
        <p className="fil">
          <Link to="/commandes">← Toutes les commandes</Link>
        </p>
        {erreur ? (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        ) : (
          <p className="muet">Chargement…</p>
        )}
      </>
    )
  }

  const decodeurs = commande.decodeurs ?? []

  return (
    <>
      <p className="fil">
        <Link to="/commandes">← Toutes les commandes</Link>
      </p>
      <div className="titre-page">
        <h1>Commande n° {commande.id}</h1>
        <span className={`pastille ${COULEUR_STATUT_COMMANDE[commande.statut]}`}>
          {LIBELLE_STATUT_COMMANDE[commande.statut]}
        </span>
      </div>
      <p>
        <strong>{commande.quantite}</strong> décodeur{commande.quantite > 1 ? 's' : ''} pour{' '}
        <strong>{commande.pdv.nom}</strong>
        {commande.pdv.localite && ` (${commande.pdv.localite})`}, depuis l’entrepôt <strong>{commande.entrepot.nom}</strong>.
      </p>
      {mixte(commande) && (
        <p className="muet">
          {TYPES_DECODEUR.filter((t) => commande.par_type[t.cle].demandes > 0)
            .map((t) => `${commande.par_type[t.cle].demandes} ${t.cle === 'NU' && commande.par_type.NU.demandes === 1 ? 'nu' : t.pluriel}`)
            .join(', ')}
        </p>
      )}
      {commande.commentaire && <p className="muet">« {commande.commentaire} »</p>}

      {erreur && (
        <p className="alerte" role="alert">
          {erreur}
        </p>
      )}

      {commande.statut === 'A_PREPARER' && (
        <Preparation commande={commande} onChange={setCommande} onEnvoyer={() => action('envoyer')} envoi={envoi} />
      )}

      {commande.statut === 'PREPAREE' && (
        <section className="carte">
          <h2>{gestionnaire ? 'À valider' : 'Envoyée à la logistique'}</h2>
          <p>
            Les {commande.quantite} décodeurs sont scannés et réservés.{' '}
            {gestionnaire
              ? 'La validation les transfère dans le stock du point de vente.'
              : 'La logistique doit maintenant valider le transfert.'}
          </p>
          {gestionnaire && (
            <div className="rangee">
              <button className="bouton principal" disabled={envoi} onClick={() => action('valider')}>
                {envoi ? 'Validation…' : `Valider le transfert vers ${commande.pdv.nom}`}
              </button>
              <button className="bouton discret" onClick={() => setAnnulation(true)}>
                Rejeter
              </button>
            </div>
          )}
        </section>
      )}

      {commande.statut === 'VALIDEE' && (
        <p className="succes">
          Les {commande.quantite} décodeurs sont dans le stock de {commande.pdv.nom}.
        </p>
      )}
      {(commande.statut === 'REJETEE' || commande.statut === 'ANNULEE') && (
        <p className="alerte ambre">
          Commande {commande.statut === 'REJETEE' ? 'rejetée' : 'annulée'} : {commande.motif}. Les décodeurs sont
          retournés dans le stock de l’entrepôt.
        </p>
      )}

      {commande.statut !== 'A_PREPARER' && decodeurs.length > 0 && (
        <section className="carte">
          <h2>Décodeurs</h2>
          <ul className="liste-scans">
            {decodeurs.map((d) => (
              <li key={d.id}>
                <code>{d.numero}</code>
                {mixte(commande) && <PastilleType type={d.type} />}
                {d.numero_carte && <span className="muet">carte {d.numero_carte}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="carte">
        <h2>Suivi</h2>
        <ul className="frise">
          <li>
            Créée le {formatDate.format(new Date(commande.cree_le))}
            {commande.cree_par && ` par ${commande.cree_par}`}
          </li>
          {commande.prepare_le && (
            <li>
              Préparée le {formatDate.format(new Date(commande.prepare_le))}
              {commande.prepare_par && ` par ${commande.prepare_par}`}
            </li>
          )}
          {commande.cloture_le && (
            <li>
              {LIBELLE_STATUT_COMMANDE[commande.statut]} le {formatDate.format(new Date(commande.cloture_le))}
              {commande.cloture_par && ` par ${commande.cloture_par}`}
            </li>
          )}
        </ul>
        {gestionnaire && commande.statut === 'A_PREPARER' && (
          <p style={{ marginTop: '1rem', marginBottom: 0 }}>
            <button className="bouton discret petit" onClick={() => setAnnulation(true)}>
              Annuler la commande
            </button>
          </p>
        )}
      </section>

      {annulation && (
        <Annulation
          commande={commande}
          onFermer={() => setAnnulation(false)}
          onFait={(c) => {
            setCommande(c)
            setAnnulation(false)
          }}
        />
      )}
    </>
  )
}

/** Vrai dès que la commande comporte autre chose que du satellite : on montre alors le détail par type. */
function mixte(commande: CommandeType) {
  return commande.par_type.TNT.demandes > 0 || commande.par_type.NU.demandes > 0
}

function Preparation(props: {
  commande: CommandeType
  onChange: (c: CommandeType) => void
  onEnvoyer: () => void
  envoi: boolean
}) {
  const { commande, onChange } = props
  const [numero, setNumero] = useState('')
  const [camera, setCamera] = useState(false)
  const [retour, setRetour] = useState<{ ok: boolean; texte: string } | null>(null)
  const champ = useRef<HTMLInputElement>(null)
  const enCours = useRef(false)

  const reste = commande.quantite - commande.scannes
  const complete = reste === 0
  // Un décodeur nu porte un numéro de la même série qu'un satellite : c'est le préparateur qui l'annonce.
  const avecNus = commande.par_type.NU.demandes > 0
  const [nus, setNus] = useState(avecNus && commande.par_type.SAT.demandes === 0)
  const type = avecNus && nus ? 'NU' : undefined
  const decodeurs = commande.decodeurs ?? []

  const scanner = useCallback(
    async (brut: string) => {
      const valeur = brut.trim()
      // Une lecture à la fois : la caméra peut lire deux codes avant que le serveur ait répondu.
      if (!valeur || enCours.current) return
      enCours.current = true
      try {
        const maj = await api<CommandeType>(`/api/commandes/${commande.id}/scans`, {
          method: 'POST',
          body: { numero: valeur, type },
        })
        onChange(maj)
        setRetour({ ok: true, texte: `${valeur} ajouté.` })
        setNumero('')
      } catch (e) {
        navigator.vibrate?.([120, 80, 120])
        setRetour({ ok: false, texte: messageErreur(e) })
      } finally {
        enCours.current = false
      }
    },
    [commande.id, onChange, type],
  )

  // Planche d'étiquettes : une photo, tous les codes-barres lus d'un coup, puis contrôle avant l'ajout.
  const photo = useRef<HTMLInputElement>(null)
  const [lecture, setLecture] = useState('')
  const [avisPhotos, setAvisPhotos] = useState('')
  const [planche, setPlanche] = useState<{ numero: string; coche: boolean; aVerifier: boolean }[] | null>(null)
  const [ajout, setAjout] = useState('')

  async function lireUnePhoto(fichier: File) {
    // D'abord les codes-barres (planche d'étiquettes) ; s'il n'y en a pas, les numéros écrits en clair
    // (photo d'un SMS, liste sur papier), lus par le serveur.
    const codes = (await lirePhoto(fichier).catch(() => [])).map((numero) => ({ numero, aVerifier: false }))
    if (codes.length > 0) return codes
    const corps = new FormData()
    corps.append('fichier', await reduirePhoto(fichier), 'photo.jpg')
    const ecrits = await api<{ numero: string; a_verifier: boolean }[]>('/api/commandes/lecture-photo', { method: 'POST', body: corps })
    return ecrits.map((n) => ({ numero: n.numero, aVerifier: n.a_verifier }))
  }

  /** Lit une ou plusieurs photos et réunit leurs numéros dans une seule liste à contrôler. */
  async function photographier(fichiers: FileList | null) {
    const photos = [...(fichiers ?? [])]
    if (photos.length === 0) return
    setRetour(null)
    setCamera(false)
    const deja = new Set((commande.decodeurs ?? []).flatMap((d) => [d.numero, d.numero_carte]))
    // Les numéros déjà dans la liste ouverte sont gardés : on peut ajouter des photos à la suite.
    const liste = [...(planche ?? [])]
    const connus = new Set(liste.map((l) => l.numero))
    const sansNumero: number[] = []
    const erreurs: string[] = []
    for (const [i, fichier] of photos.entries()) {
      setLecture(photos.length > 1 ? `Lecture de la photo ${i + 1} / ${photos.length}…` : 'Lecture de la photo…')
      try {
        const lus = await lireUnePhoto(fichier)
        if (lus.length === 0) sansNumero.push(i + 1)
        for (const l of lus) {
          if (connus.has(l.numero)) continue
          connus.add(l.numero)
          liste.push({ ...l, coche: !deja.has(l.numero) })
        }
      } catch (e) {
        erreurs.push(`photo ${i + 1} : ${messageErreur(e)}`)
      }
    }
    setLecture('')
    if (photo.current) photo.current.value = ''
    if (liste.length > 0) setPlanche(liste)
    const remarques = [
      sansNumero.length > 0 &&
        (photos.length === 1
          ? 'Aucun numéro lu sur cette photo. Rapprochez-vous, évitez les reflets et reprenez la photo.'
          : `Aucun numéro lu sur la ou les photos n° ${sansNumero.join(', ')} : reprenez-les.`),
      ...erreurs,
    ].filter(Boolean)
    setAvisPhotos(remarques.join(' '))
    if (liste.length === 0 && remarques.length > 0) setRetour({ ok: false, texte: remarques.join(' ') })
  }

  async function ajouterPlanche() {
    const choisis = [...new Set((planche ?? []).filter((l) => l.coche).map((l) => l.numero.trim()).filter(Boolean))]
    // Les refus sont regroupés par motif : vingt fois la même phrase ne se lit pas.
    const refus = new Map<string, string[]>()
    let ajoutes = 0
    for (const [i, numero] of choisis.entries()) {
      setAjout(`${i + 1} / ${choisis.length}`)
      try {
        onChange(await api<CommandeType>(`/api/commandes/${commande.id}/scans`, { method: 'POST', body: { numero, type } }))
        ajoutes += 1
      } catch (e) {
        const motif = messageErreur(e).replace(numero, '').replace(/\s+/g, ' ')
        refus.set(motif, [...(refus.get(motif) ?? []), numero])
      }
    }
    setAjout('')
    setPlanche(null)
    if (refus.size > 0) navigator.vibrate?.([120, 80, 120])
    setRetour({
      ok: refus.size === 0,
      texte:
        `${ajoutes} décodeur(s) ajouté(s).` +
        [...refus].map(([motif, numeros]) => ` ${numeros.length} refusé(s) : ${motif} (${numeros.join(', ')})`).join(''),
    })
  }

  const coches = (planche ?? []).filter((l) => l.coche).length

  const erreurCamera = useCallback((message: string) => {
    setCamera(false)
    setRetour({ ok: false, texte: message })
  }, [])

  useEffect(() => {
    if (complete) setCamera(false)
  }, [complete])

  async function retirer(decodeurId: number, libelle: string) {
    try {
      props.onChange(await api<CommandeType>(`/api/commandes/${commande.id}/scans/${decodeurId}`, { method: 'DELETE' }))
      setRetour({ ok: true, texte: `${libelle} retiré de la commande.` })
    } catch (e) {
      setRetour({ ok: false, texte: messageErreur(e) })
    }
  }

  function soumettre(e: FormEvent) {
    e.preventDefault()
    scanner(numero).then(() => champ.current?.focus())
  }

  return (
    <section className="carte">
      <h2>Préparation</h2>
      <p className="progression">
        <strong>
          {commande.scannes} / {commande.quantite}
        </strong>
        <span className="muet">{complete ? 'tout est scanné' : `encore ${reste} à scanner`}</span>
      </p>
      <div className="jauge" role="progressbar" aria-valuemin={0} aria-valuemax={commande.quantite} aria-valuenow={commande.scannes}>
        <span style={{ width: `${(commande.scannes / commande.quantite) * 100}%` }} />
      </div>

      {mixte(commande) && (
        <p className="compteurs-types">
          {TYPES_DECODEUR.filter((t) => commande.par_type[t.cle].demandes > 0).map((t) => {
            const c = commande.par_type[t.cle]
            return (
              <span key={t.cle} className={c.scannes >= c.demandes ? 'fait' : undefined}>
                {t.libelle} <strong>{c.scannes} / {c.demandes}</strong>
              </span>
            )
          })}
        </p>
      )}

      {!complete && (
        <>
          {avecNus && commande.par_type.SAT.demandes > 0 && (
            <div className="segments" role="group" aria-label="Type des décodeurs que je scanne">
              <button type="button" className={nus ? '' : 'actif'} aria-pressed={!nus} onClick={() => setNus(false)}>
                Je scanne des satellites
              </button>
              <button type="button" className={nus ? 'actif' : ''} aria-pressed={nus} onClick={() => setNus(true)}>
                Je scanne des décodeurs nus
              </button>
            </div>
          )}
          {commande.par_type.TNT.demandes > 0 && (
            <p className="muet petit-texte">Les décodeurs TNT (numéro en 613) sont reconnus tout seuls.</p>
          )}
          {camera && <Camera onCode={scanner} onErreur={erreurCamera} />}
          <form className="saisie-scan" onSubmit={soumettre}>
            <input
              ref={champ}
              value={numero}
              onChange={(e) => setNumero(e.target.value)}
              inputMode="numeric"
              autoComplete="off"
              placeholder="Numéro du décodeur"
              aria-label="Numéro du décodeur"
              autoFocus
            />
            <button className="bouton principal" disabled={!numero.trim()}>
              Ajouter
            </button>
          </form>
          <input
            ref={photo}
            type="file"
            accept="image/*"
            multiple
            hidden
            onChange={(e) => photographier(e.target.files)}
          />
          <button type="button" className="bouton discret large" disabled={!!lecture} onClick={() => photo.current?.click()}>
            {lecture || 'Lire les numéros sur des photos'}
          </button>
          <p className="muet petit-texte">
            Feuilles de codes-barres ou listes de numéros (SMS, papier). Choisissez plusieurs photos à la fois :
            tous leurs numéros sont réunis dans une seule liste, que vous contrôlez avant de tout ajouter d’un coup.
          </p>
          {cameraDisponible() ? (
            <button type="button" className="bouton discret large" onClick={() => setCamera(!camera)}>
              {camera ? 'Fermer la caméra' : 'Scanner avec la caméra'}
            </button>
          ) : (
            <p className="muet petit-texte">
              La lecture par caméra n’est pas disponible sur ce navigateur. Saisissez le numéro, ou utilisez une
              douchette : elle remplit le champ et valide toute seule.
            </p>
          )}
        </>
      )}

      {planche && (
        <Modale titre="Numéros lus sur les photos" onFermer={() => (ajout || lecture ? undefined : setPlanche(null))}>
          <p>
            <strong>{planche.length} numéro(s) lu(s).</strong> Comparez-les aux photos : corrigez un chiffre mal lu
            directement dans la case, décochez ce qui ne doit pas être ajouté. S’il en manque, ajoutez-les ensuite à
            la main.
          </p>
          {avisPhotos && (
            <p className="alerte ambre" role="alert">
              {avisPhotos}
            </p>
          )}
          {planche.some((l) => l.aVerifier) && (
            <p className="alerte ambre">Les numéros marqués « à vérifier » ont été lus avec un doute.</p>
          )}
          <ul className="liste-planche">
            {planche.map((l, i) => (
              <li key={i}>
                <input
                  type="checkbox"
                  aria-label={`Ajouter ${l.numero}`}
                  checked={l.coche}
                  disabled={!!ajout}
                  onChange={(e) => setPlanche(planche.map((x, j) => (j === i ? { ...x, coche: e.target.checked } : x)))}
                />
                <input
                  className="numero-lu"
                  inputMode="numeric"
                  aria-label={`Numéro ${i + 1}`}
                  value={l.numero}
                  disabled={!!ajout}
                  onChange={(e) => setPlanche(planche.map((x, j) => (j === i ? { ...x, numero: e.target.value } : x)))}
                />
                {l.aVerifier && <span className="pastille ambre">à vérifier</span>}
              </li>
            ))}
          </ul>
          {coches > reste && (
            <p className="alerte" role="alert">
              {coches} cochés, mais il ne reste que {reste} décodeur(s) à scanner pour cette commande. Décochez-en{' '}
              {coches - reste}.
            </p>
          )}
          <div className="modale-actions">
            <button className="bouton discret" disabled={!!ajout || !!lecture} onClick={() => setPlanche(null)}>
              Annuler
            </button>
            <button className="bouton discret" disabled={!!ajout || !!lecture} onClick={() => photo.current?.click()}>
              {lecture || 'Ajouter d’autres photos'}
            </button>
            <button className="bouton principal" disabled={!!ajout || !!lecture || coches === 0 || coches > reste} onClick={ajouterPlanche}>
              {ajout ? `Ajout ${ajout}…` : `Ajouter ${coches} décodeur(s)`}
            </button>
          </div>
        </Modale>
      )}

      {retour && (
        <p className={retour.ok ? 'succes' : 'alerte'} role={retour.ok ? 'status' : 'alert'} style={{ marginTop: '0.75rem' }}>
          {retour.texte}
        </p>
      )}

      {complete && (
        <button className="bouton principal large grand" disabled={props.envoi} onClick={props.onEnvoyer}>
          {props.envoi ? 'Envoi…' : 'Envoyer à la logistique'}
        </button>
      )}

      {decodeurs.length > 0 && (
        <>
          <h3>Décodeurs scannés</h3>
          <ul className="liste-scans">
            {decodeurs.map((d) => (
              <li key={d.id}>
                <code>{d.numero}</code>
                {mixte(commande) && <PastilleType type={d.type} />}
                <button className="bouton discret petit" onClick={() => retirer(d.id, d.numero)}>
                  Retirer
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function Annulation(props: { commande: CommandeType; onFermer: () => void; onFait: (c: CommandeType) => void }) {
  const rejet = props.commande.statut === 'PREPAREE'
  const [motif, setMotif] = useState('')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      props.onFait(
        await api<CommandeType>(`/api/commandes/${props.commande.id}/annuler`, { method: 'POST', body: { motif } }),
      )
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={rejet ? 'Rejeter la commande' : 'Annuler la commande'} onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        <p>
          {props.commande.scannes > 0
            ? `Les ${props.commande.scannes} décodeur(s) scanné(s) redeviendront disponibles dans l’entrepôt.`
            : 'Aucun décodeur n’est encore scanné.'}{' '}
          Cette décision est définitive.
        </p>
        <label className="champ">
          Motif
          <input value={motif} onChange={(e) => setMotif(e.target.value)} minLength={3} maxLength={255} required autoFocus />
        </label>
        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <div className="modale-actions">
          <button type="button" className="bouton discret" onClick={props.onFermer}>
            Conserver la commande
          </button>
          <button className="bouton principal" disabled={envoi}>
            {envoi ? 'Enregistrement…' : rejet ? 'Rejeter' : 'Annuler la commande'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
