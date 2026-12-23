import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, formatNombre, jour, messageErreur, periode, type Campagne, type TableauDeBord as Donnees } from '../api'
import { useAuth } from '../auth'
import BoutonExport from './BoutonExport'
import { Anneau, BarresJours } from './Graphiques'
import Icone, { type NomIcone } from './Icone'
import Modale from './Modale'

const PERIODES = [7, 30, 90]

export default function TableauDeBord() {
  const { utilisateur } = useAuth()
  const [jours, setJours] = useState(30)
  const [donnees, setDonnees] = useState<Donnees | null>(null)
  const [erreur, setErreur] = useState('')
  const [reglage, setReglage] = useState(false)
  const [campagne, setCampagne] = useState<Campagne | null>(null)

  const charger = useCallback(async () => {
    try {
      setDonnees(await api<Donnees>(`/api/tableau-de-bord?jours=${jours}`))
      setErreur('')
      // La campagne d'objectifs la plus récente ; son absence ne doit pas empêcher d'afficher le reste.
      api<Campagne[]>('/api/objectifs')
        .then((liste) => setCampagne(liste[0] ?? null))
        .catch(() => {})
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [jours])

  useEffect(() => {
    charger()
  }, [charger])

  if (!donnees) {
    return (
      <>
        <h1>Bonjour, {utilisateur?.nom}</h1>
        {erreur ? (
          <p className="alerte" role="alert">
            {erreur}{' '}
            <button className="lien" onClick={charger}>
              Réessayer
            </button>
          </p>
        ) : (
          <p className="muet">Chargement…</p>
        )}
      </>
    )
  }

  const { stock, a_faire: aFaire, seuils } = donnees
  const debut = new Date(Date.now() - jours * 86400000).toISOString().slice(0, 10)

  const chronologie = [...donnees.activite].reverse()
  const recrutements = donnees.activite.reduce((s, a) => s + a.recrutements, 0)
  const atteint = campagne && campagne.objectif > 0 ? Math.round((100 * campagne.realise) / campagne.objectif) : 0
  const selecteur = (
    <select aria-label="Période" value={jours} onChange={(e) => setJours(Number(e.target.value))} style={{ width: 'auto' }}>
      {PERIODES.map((p) => (
        <option key={p} value={p}>
          {p} derniers jours
        </option>
      ))}
    </select>
  )

  return (
    <>
      <div className="titre-page">
        <div>
          <h1>Tableau de bord</h1>
          <p className="muet sous-titre">Bonjour, {utilisateur?.nom}</p>
        </div>
        {selecteur}
      </div>

      <div className="grille">
        <Tuile icone="entrepots" vers="/entrepots" libelle="Disponibles en entrepôt" valeur={stock.en_entrepot} detail={`${formatNombre.format(stock.reserves)} réservés pour une commande`} />
        <Tuile icone="pdv" vers="/points-de-vente" libelle="Chez les points de vente" valeur={stock.chez_pdv} detail={`${formatNombre.format(stock.vendus)} vendus (rapprochés)`} />
        <Tuile icone="tendance" vers="/rapports" libelle={`Recrutements sur ${jours} j`} valeur={recrutements} detail={`${donnees.activite.length} rapport${donnees.activite.length > 1 ? 's' : ''} importé${donnees.activite.length > 1 ? 's' : ''}`} />
        <Tuile
          icone="objectifs"
          vers="/objectifs"
          libelle={campagne ? `Objectif ${campagne.nom}` : 'Objectifs'}
          valeur={campagne ? `${atteint} %` : '—'}
          detail={campagne ? `${formatNombre.format(campagne.realise)} sur ${formatNombre.format(campagne.objectif)}` : 'Aucune campagne importée'}
        />
      </div>

      <div className="panneaux">
        <section className="carte panneau-large">
          <div className="carte-titre">
            <h2>Recrutements par jour</h2>
            <span className="muet petit-texte">{jours} derniers jours</span>
          </div>
          {chronologie.length === 0 ? (
            <p className="vide">Aucun rapport importé sur cette période.</p>
          ) : (
            <BarresJours jours={chronologie} />
          )}
        </section>
        <section className="carte">
          <div className="carte-titre">
            <h2>Où sont les décodeurs</h2>
          </div>
          <Anneau
            titreCentre="décodeurs"
            parts={[
              { libelle: 'Disponibles en entrepôt', valeur: stock.en_entrepot },
              { libelle: 'Réservés', valeur: stock.reserves },
              { libelle: 'Chez les points de vente', valeur: stock.chez_pdv },
              { libelle: 'Vendus', valeur: stock.vendus },
            ]}
          />
        </section>
      </div>

      <div className="panneaux trois">
        <section className="carte">
          <div className="carte-titre">
            <h2>À faire</h2>
          </div>
          <ul className="a-faire">
            <AFaire vers="/rapports" libelle="Dernier rapport importé" valeur={aFaire.dernier_rapport ? jour(aFaire.dernier_rapport) : 'Aucun'} attention={aFaire.jours_sans_rapport > 0} detail={aFaire.jours_sans_rapport > 0 ? `${aFaire.jours_sans_rapport} jour${aFaire.jours_sans_rapport > 1 ? 's' : ''} de retard` : undefined} />
            <AFaire vers="/commandes" libelle="Commandes à valider" valeur={aFaire.commandes_a_valider} attention={aFaire.commandes_a_valider > 0} />
            <AFaire vers="/commandes" libelle="Commandes en préparation" valeur={aFaire.commandes_a_preparer} />
            <AFaire vers="/ecarts" libelle="Écarts à traiter" valeur={aFaire.ecarts_a_traiter} attention={aFaire.ecarts_a_traiter > 0} />
          </ul>
        </section>
        <section className="carte">
          <div className="carte-titre">
            <h2>Points de vente les plus actifs</h2>
          </div>
          {donnees.meilleurs_pdvs.length === 0 ? (
            <p className="vide">Aucune activité sur cette période.</p>
          ) : (
            <ol className="classement">
              {donnees.meilleurs_pdvs.slice(0, 5).map((p, i) => (
                <li key={p.numdist}>
                  <span className="rang">{i + 1}</span>
                  <span className="classement-nom">
                    {p.pdv_id ? <Link to={`/points-de-vente/${p.pdv_id}`}>{p.nom}</Link> : <strong>{p.nom}</strong>}
                    <span className="muet petit-texte">{formatNombre.format(p.reabonnements)} réabonnements</span>
                  </span>
                  <strong>{formatNombre.format(p.recrutements)}</strong>
                </li>
              ))}
            </ol>
          )}
        </section>
        <section className="carte carte-accent">
          <div className="carte-titre">
            <h2>{campagne ? `Campagne ${campagne.nom}` : 'Objectifs'}</h2>
          </div>
          {campagne ? (
            <>
              <p className="muet petit-texte">{periode(campagne)}</p>
              <p className="progression">
                <strong>{atteint} %</strong>
                <span>
                  {formatNombre.format(campagne.realise)} sur {formatNombre.format(campagne.objectif)} recrutements
                </span>
              </p>
              <div className="jauge" aria-hidden="true">
                <span style={{ width: `${Math.min(atteint, 100)}%` }} />
              </div>
              <Link to={`/objectifs/${campagne.id}`} className="bouton discret petit">
                Voir par point de vente
              </Link>
            </>
          ) : (
            <>
              <p className="muet">Importez le fichier des objectifs pour suivre l’avancement de chaque point de vente.</p>
              <Link to="/objectifs" className="bouton discret petit">
                Importer des objectifs
              </Link>
            </>
          )}
        </section>
      </div>

      <div className="section-titre">
        <h2>Stock bas</h2>
        <button className="bouton discret petit" onClick={() => setReglage(true)}>
          Régler les seuils
        </button>
      </div>
      <p className="muet petit-texte">
        Points de vente déjà servis dont le stock est de {seuils.seuil_pdv} décodeur{seuils.seuil_pdv > 1 ? 's' : ''} ou
        moins, et entrepôts à {seuils.seuil_entrepot} ou moins.
      </p>
      {donnees.entrepots_stock_bas.map((e) => (
        <p key={e.id} className="alerte ambre">
          Entrepôt <Link to={`/entrepots/${e.id}`}>{e.nom}</Link> : {formatNombre.format(e.en_stock)} décodeur
          {e.en_stock > 1 ? 's' : ''} disponible{e.en_stock > 1 ? 's' : ''}.
        </p>
      ))}
      {donnees.pdvs_stock_bas.length === 0 ? (
        <p className="muet">Aucun point de vente sous le seuil.</p>
      ) : (
        <div className="tableau-defilant">
          <table className="tableau">
            <thead>
              <tr>
                <th>Point de vente</th>
                <th>Localité</th>
                <th className="nombre">Stock</th>
                <th className="nombre">Ventes sur {jours} j</th>
                <th>Commande</th>
              </tr>
            </thead>
            <tbody>
              {donnees.pdvs_stock_bas.map((p) => (
                <tr key={p.id}>
                  <td data-libelle="Nom">
                    <Link to={`/points-de-vente/${p.id}`}>{p.nom}</Link>
                    {p.numero && <div className="muet petit-texte">N° {p.numero}</div>}
                  </td>
                  <td data-libelle="Localité">{p.localite ?? '—'}</td>
                  <td data-libelle="Stock" className="nombre">
                    {p.stock === 0 ? <span className="pastille rouge">0</span> : p.stock}
                  </td>
                  <td data-libelle={`Ventes sur ${jours} j`} className="nombre">
                    {p.ventes_periode}
                  </td>
                  <td data-libelle="Commande">
                    {p.commande_en_cours ? <span className="pastille vert">En cours</span> : <span className="muet">Aucune</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="section-titre">
        <h2>Activité du réseau</h2>
        <div className="rangee">
          <BoutonExport chemin={`/api/exports/activite?debut=${debut}`} />
        </div>
      </div>
      {donnees.activite.length === 0 ? (
        <p className="muet">Aucun rapport importé sur cette période.</p>
      ) : (
        <>
          <div className="tableau-defilant">
            <table className="tableau">
              <thead>
                <tr>
                  <th>Rapport du</th>
                  <th className="nombre">Recrutements</th>
                  <th className="nombre">Réabonnements</th>
                  <th className="nombre">Écarts</th>
                </tr>
              </thead>
              <tbody>
                {donnees.activite.slice(0, 10).map((a) => (
                  <tr key={a.import_id}>
                    <td data-libelle="Nom">
                      <Link to={`/rapports/${a.import_id}`}>{jour(a.jour)}</Link>
                    </td>
                    <td data-libelle="Recrutements" className="nombre">
                      {formatNombre.format(a.recrutements)}
                    </td>
                    <td data-libelle="Réabonnements" className="nombre">
                      {formatNombre.format(a.reabonnements)}
                    </td>
                    <td data-libelle="Écarts" className="nombre">
                      {formatNombre.format(a.ecarts)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {donnees.activite.length > 10 && (
            <p className="muet petit-texte">Les 10 rapports les plus récents sur {donnees.activite.length}.</p>
          )}

          <h3>Points de vente les plus actifs</h3>
          <div className="tableau-defilant">
            <table className="tableau">
              <thead>
                <tr>
                  <th>Point de vente</th>
                  <th className="nombre">Recrutements</th>
                  <th className="nombre">Réabonnements</th>
                  <th className="nombre">Montant TTC (GNF)</th>
                </tr>
              </thead>
              <tbody>
                {donnees.meilleurs_pdvs.map((p) => (
                  <tr key={p.numdist}>
                    <td data-libelle="Nom">
                      {p.pdv_id ? <Link to={`/points-de-vente/${p.pdv_id}`}>{p.nom}</Link> : <strong>{p.nom}</strong>}
                      <div className="muet petit-texte">
                        N° {p.numdist}
                        {!p.pdv_id && ' · absent de votre liste'}
                      </div>
                    </td>
                    <td data-libelle="Recrutements" className="nombre">
                      {formatNombre.format(p.recrutements)}
                    </td>
                    <td data-libelle="Réabonnements" className="nombre">
                      {formatNombre.format(p.reabonnements)}
                    </td>
                    <td data-libelle="Montant TTC (GNF)" className="nombre">
                      {formatNombre.format(Math.round(p.montant_ttc))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {reglage && (
        <ReglageSeuils
          seuils={seuils}
          onFermer={() => setReglage(false)}
          onRegle={() => {
            setReglage(false)
            charger()
          }}
        />
      )}
    </>
  )
}

function Tuile(props: { libelle: string; valeur: number | string; icone: NomIcone; vers: string; detail?: string }) {
  return (
    <Link to={props.vers} className="tuile">
      <span className="tuile-icone">
        <Icone nom={props.icone} taille={22} />
      </span>
      <span>{props.libelle}</span>
      <strong>{typeof props.valeur === 'number' ? formatNombre.format(props.valeur) : props.valeur}</strong>
      {props.detail && <span className="tuile-detail">{props.detail}</span>}
    </Link>
  )
}

function AFaire(props: { vers: string; libelle: string; valeur: number | string; attention?: boolean; detail?: string }) {
  return (
    <li>
      <Link to={props.vers}>
        <span>
          {props.libelle}
          {props.detail && <span className="muet petit-texte a-faire-detail">{props.detail}</span>}
        </span>
        <span className={props.attention ? 'pastille ambre' : 'pastille gris'}>
          {typeof props.valeur === 'number' ? formatNombre.format(props.valeur) : props.valeur}
        </span>
      </Link>
    </li>
  )
}

function ReglageSeuils(props: { seuils: Donnees['seuils']; onFermer: () => void; onRegle: () => void }) {
  const [pdv, setPdv] = useState(String(props.seuils.seuil_pdv))
  const [entrepot, setEntrepot] = useState(String(props.seuils.seuil_entrepot))
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function soumettre(e: FormEvent) {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    try {
      await api('/api/parametres/seuils', {
        method: 'PUT',
        body: { seuil_pdv: Number(pdv), seuil_entrepot: Number(entrepot) },
      })
      props.onRegle()
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre="Seuils d’alerte de stock" onFermer={props.onFermer}>
      <form onSubmit={soumettre}>
        <label className="champ">
          Point de vente : alerte à partir de
          <input type="number" inputMode="numeric" min={0} max={1000} value={pdv} onChange={(e) => setPdv(e.target.value)} required autoFocus />
          <span className="aide">Un point de vente est signalé quand il lui reste ce nombre de décodeurs ou moins.</span>
        </label>
        <label className="champ">
          Entrepôt : alerte à partir de
          <input type="number" inputMode="numeric" min={0} max={100000} value={entrepot} onChange={(e) => setEntrepot(e.target.value)} required />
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
            {envoi ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
