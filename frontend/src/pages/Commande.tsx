import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  api,
  COULEUR_STATUT_COMMANDE,
  formatDate,
  LIBELLE_STATUT_COMMANDE,
  messageErreur,
  type Commande as CommandeType,
} from '../api'
import { useAuth } from '../auth'
import Camera, { cameraDisponible, lirePhoto } from '../components/Camera'
import Modale from '../components/Modale'

export default function Commande() {
  const { id } = useParams()
  const { utilisateur } = useAuth()
  const gestionnaire = utilisateur?.role !== 'SUIVI_ENTREPOT'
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
          body: { numero: valeur },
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
    [commande.id, onChange],
  )

  // Planche d'étiquettes : une photo, tous les codes-barres lus d'un coup, puis contrôle avant l'ajout.
  const photo = useRef<HTMLInputElement>(null)
  const [lecture, setLecture] = useState(false)
  const [planche, setPlanche] = useState<{ numero: string; coche: boolean }[] | null>(null)
  const [ajout, setAjout] = useState('')

  async function photographier(fichier: File | undefined) {
    if (!fichier) return
    setRetour(null)
    setLecture(true)
    setCamera(false)
    try {
      const lus = await lirePhoto(fichier)
      if (lus.length === 0) {
        setRetour({ ok: false, texte: 'Aucun code-barres lu sur cette photo. Rapprochez-vous, évitez les reflets et reprenez la photo.' })
      } else {
        const deja = new Set((commande.decodeurs ?? []).flatMap((d) => [d.numero, d.numero_carte]))
        setPlanche(lus.map((numero) => ({ numero, coche: !deja.has(numero) })))
      }
    } catch {
      setRetour({ ok: false, texte: 'La photo n’a pas pu être lue. Vérifiez le réseau et réessayez.' })
    } finally {
      setLecture(false)
      if (photo.current) photo.current.value = ''
    }
  }

  async function ajouterPlanche() {
    const choisis = (planche ?? []).filter((l) => l.coche).map((l) => l.numero)
    // Les refus sont regroupés par motif : vingt fois la même phrase ne se lit pas.
    const refus = new Map<string, string[]>()
    let ajoutes = 0
    for (const [i, numero] of choisis.entries()) {
      setAjout(`${i + 1} / ${choisis.length}`)
      try {
        onChange(await api<CommandeType>(`/api/commandes/${commande.id}/scans`, { method: 'POST', body: { numero } }))
        ajoutes += 1
      } catch (e) {
        const motif = messageErreur(e).replace(numero, 'ce décodeur')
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

      {!complete && (
        <>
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
            capture="environment"
            hidden
            onChange={(e) => photographier(e.target.files?.[0])}
          />
          <button type="button" className="bouton discret large" disabled={lecture} onClick={() => photo.current?.click()}>
            {lecture ? 'Lecture de la photo…' : 'Photographier une planche d’étiquettes'}
          </button>
          <p className="muet petit-texte">
            Une seule photo de la feuille de codes-barres : tous les numéros sont lus d’un coup, vous les contrôlez
            avant de les ajouter.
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
        <Modale titre="Codes-barres lus sur la photo" onFermer={() => (ajout ? undefined : setPlanche(null))}>
          <p>
            <strong>{planche.length} code(s) lu(s).</strong> Comptez les étiquettes de la feuille : s’il en manque,
            ajoutez-les ensuite à la main ou reprenez la photo.
          </p>
          <ul className="liste-planche">
            {planche.map((l, i) => (
              <li key={l.numero}>
                <label className="case">
                  <input
                    type="checkbox"
                    checked={l.coche}
                    disabled={!!ajout}
                    onChange={(e) => setPlanche(planche.map((x, j) => (j === i ? { ...x, coche: e.target.checked } : x)))}
                  />
                  <code>{l.numero}</code>
                </label>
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
            <button className="bouton discret" disabled={!!ajout} onClick={() => setPlanche(null)}>
              Annuler
            </button>
            <button className="bouton principal" disabled={!!ajout || coches === 0 || coches > reste} onClick={ajouterPlanche}>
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
