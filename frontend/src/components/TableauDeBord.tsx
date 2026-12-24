import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import Lien from './Lien'
import { api, droits, formatNombre, jour, messageErreur, TYPES_DECODEUR, type Entrepot, type TableauDeBord as Donnees, type TypeDecodeur } from '../api'
import { useAuth } from '../auth'
import BoutonExport from './BoutonExport'
import { Anneau, BarresJours } from './Graphiques'
import Icone, { type NomIcone } from './Icone'
import Modale from './Modale'
import Pagine from './Pagination'

const PERIODES = [7, 30, 90]

export default function TableauDeBord() {
  const { utilisateur } = useAuth()
  const [jours, setJours] = useState(30)
  const [donnees, setDonnees] = useState<Donnees | null>(null)
  const [erreur, setErreur] = useState('')
  const [reglage, setReglage] = useState(false)
  const [entrepots, setEntrepots] = useState<Entrepot[]>([])

  const charger = useCallback(async () => {
    try {
      const [tableau, lieux] = await Promise.all([api<Donnees>(`/api/tableau-de-bord?jours=${jours}`), api<Entrepot[]>('/api/entrepots')])
      setDonnees(tableau)
      setEntrepots(lieux.filter((e) => e.actif))
      setErreur('')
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
  const peut = droits(utilisateur?.role ?? 'SUIVI_ENTREPOT')
  const debut = new Date(Date.now() - jours * 86400000).toISOString().slice(0, 10)

  const chronologie = [...donnees.activite].reverse()
  const recrutements = donnees.activite.reduce((s, a) => s + a.recrutements, 0)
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

      <div className="grille tuiles">
        <Tuile ton="pleine" icone="entrepots" vers="/entrepots" libelle="Disponibles en entrepôt" valeur={stock.en_entrepot}>
          <PucesTypes quantites={stock.en_entrepot_par_type} />
          <span className="tuile-detail">{formatNombre.format(stock.reserves)} réservés pour une commande</span>
        </Tuile>
        <Tuile ton="menthe" icone="pdv" vers="/points-de-vente" libelle="Chez les points de vente" valeur={stock.chez_pdv}>
          <PucesTypes quantites={stock.chez_pdv_par_type} />
        </Tuile>
        <Tuile ton="ambre" icone="tendance" vers="/rapports" libelle={`Recrutements sur ${jours} j`} valeur={recrutements}>
          <span className="tuile-detail">
            {donnees.activite.length} rapport{donnees.activite.length > 1 ? 's' : ''} importé{donnees.activite.length > 1 ? 's' : ''}
          </span>
        </Tuile>
        <Tuile ton="violet" icone="decodeurs" vers="/decodeurs" libelle="Vendus" valeur={stock.vendus}>
          <span className="tuile-detail">depuis la mise en service</span>
        </Tuile>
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

      <div className="panneaux">
        <section className="carte">
          <div className="carte-titre">
            <h2>Stock des entrepôts</h2>
            {peut.stock && (
              <button className="bouton discret petit" onClick={() => setReglage(true)}>
                Régler les seuils
              </button>
            )}
          </div>
          <p className="legende-types">
            {TYPES_DECODEUR.map((t) => (
              <span key={t.cle}>
                <i className={`point type-${t.cle.toLowerCase()}`} />
                {t.libelle}
              </span>
            ))}
            <span className="muet">Stock bas : {seuils.seuil_entrepot} ou moins</span>
          </p>
          {entrepots.length === 0 ? (
            <p className="vide">Aucun entrepôt actif.</p>
          ) : (
            <ul className="stock-entrepots">
              {entrepots.map((e) => (
                <StockEntrepot key={e.id} entrepot={e} bas={donnees.entrepots_stock_bas.find((b) => b.id === e.id)?.types_bas ?? []} />
              ))}
            </ul>
          )}
        </section>
        <section className="carte">
          <div className="carte-titre">
            <h2>À faire</h2>
          </div>
          <ul className="a-faire">
            <AFaire vers="/rapports" libelle="Dernier rapport importé" valeur={aFaire.dernier_rapport ? jour(aFaire.dernier_rapport) : 'Aucun'} attention={aFaire.jours_sans_rapport > 0} detail={aFaire.jours_sans_rapport > 0 ? `${aFaire.jours_sans_rapport} jour${aFaire.jours_sans_rapport > 1 ? 's' : ''} de retard` : undefined} />
            {peut.commandes && (
              <>
                <AFaire vers="/commandes" libelle="Commandes à valider" valeur={aFaire.commandes_a_valider} attention={aFaire.commandes_a_valider > 0} />
                <AFaire vers="/commandes" libelle="Commandes en préparation" valeur={aFaire.commandes_a_preparer} />
              </>
            )}
            <AFaire vers="/ecarts" libelle="Écarts à traiter" valeur={aFaire.ecarts_a_traiter} attention={aFaire.ecarts_a_traiter > 0} />
          </ul>
        </section>
      </div>

      <div className="panneaux">
        <section className="carte">
          <div className="carte-titre">
            <h2>Points de vente à réapprovisionner</h2>
            <span className={donnees.pdvs_stock_bas.length > 0 ? 'pastille ambre' : 'pastille vert'}>{donnees.pdvs_stock_bas.length}</span>
          </div>
          <p className="muet petit-texte">
            Points de vente déjà servis dont le stock est de {seuils.seuil_pdv} décodeur{seuils.seuil_pdv > 1 ? 's' : ''} ou moins.
          </p>
          {donnees.pdvs_stock_bas.length === 0 ? (
            <p className="vide">Aucun point de vente sous le seuil.</p>
          ) : (
            <Pagine lignes={donnees.pdvs_stock_bas} taille={10}>
              {(lignesPage) => (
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
                      {lignesPage.map((p) => (
                        <tr key={p.id}>
                          <td data-libelle="Nom">
                            <Lien to={`/points-de-vente/${p.id}`}>{p.nom}</Lien>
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
            </Pagine>
          )}
        </section>
        <section className="carte">
          <div className="carte-titre">
            <h2>Points de vente les plus actifs</h2>
            <Lien to="/performances" className="petit-texte">
              Tout voir
            </Lien>
          </div>
          {donnees.meilleurs_pdvs.length === 0 ? (
            <p className="vide">Aucune activité sur cette période.</p>
          ) : (
            <ol className="classement">
              {donnees.meilleurs_pdvs.slice(0, 6).map((p, i) => (
                <li key={p.numdist}>
                  <span className="rang">{i + 1}</span>
                  <span className="classement-nom">
                    {p.pdv_id ? <Lien to={`/points-de-vente/${p.pdv_id}`}>{p.nom}</Lien> : <strong>{p.nom}</strong>}
                    <span className="muet petit-texte">{formatNombre.format(p.reabonnements)} réabonnements</span>
                  </span>
                  <strong>{formatNombre.format(p.recrutements)}</strong>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>

      <section className="carte">
        <div className="carte-titre">
          <h2>Activité du réseau</h2>
          <BoutonExport chemin={`/api/exports/activite?debut=${debut}`} />
        </div>
        {donnees.activite.length === 0 ? (
          <p className="vide">Aucun rapport importé sur cette période.</p>
        ) : (
          <Pagine lignes={donnees.activite} taille={10}>
            {(lignesPage) => (
              <div className="tableau-defilant">
                <table className="tableau">
                  <thead>
                    <tr>
                      <th>Rapport du</th>
                      <th className="nombre">Recrutements satellite</th>
                      <th className="nombre">Recrutements TNT</th>
                      <th className="nombre">Réabonnements</th>
                      <th className="nombre">Écarts</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lignesPage.map((a) => (
                      <tr key={a.import_id}>
                        <td data-libelle="Nom">
                          <Lien to={`/rapports/${a.import_id}`}>{a.jour_fin && a.jour_fin !== a.jour ? `${jour(a.jour)} au ${jour(a.jour_fin)}` : jour(a.jour)}</Lien>
                        </td>
                        <td data-libelle="Recrutements satellite" className="nombre">
                          {formatNombre.format(a.recrutements)}
                        </td>
                        <td data-libelle="Recrutements TNT" className="nombre">
                          {formatNombre.format(a.recrutements_tnt ?? 0)}
                        </td>
                        <td data-libelle="Réabonnements" className="nombre">
                          {formatNombre.format(a.reabonnements)}
                        </td>
                        <td data-libelle="Écarts" className="nombre">
                          {a.ecarts > 0 ? <span className="pastille ambre">{formatNombre.format(a.ecarts)}</span> : 0}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Pagine>
        )}
      </section>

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

/** Une quantité par type, chacune précédée de la pastille de couleur du type. */
function PucesTypes({ quantites }: { quantites: Record<TypeDecodeur, number> }) {
  return (
    <span className="puces-types">
      {TYPES_DECODEUR.map((t) => (
        <span key={t.cle}>
          <i className={`point type-${t.cle.toLowerCase()}`} />
          {t.libelle} <b>{formatNombre.format(quantites[t.cle])}</b>
        </span>
      ))}
    </span>
  )
}

function Tuile(props: { libelle: string; valeur: number; icone: NomIcone; vers: string; ton: 'pleine' | 'menthe' | 'ambre' | 'violet'; children?: ReactNode }) {
  return (
    <Lien to={props.vers} className={`tuile ton-${props.ton}`}>
      <span className="tuile-icone">
        <Icone nom={props.icone} taille={22} />
      </span>
      <span>{props.libelle}</span>
      <strong>{formatNombre.format(props.valeur)}</strong>
      {props.children}
    </Lien>
  )
}

/** Un entrepôt : son total, une barre partagée entre les trois types, et le détail chiffré avec les types bas. */
function StockEntrepot({ entrepot, bas }: { entrepot: Entrepot; bas: TypeDecodeur[] }) {
  const total = entrepot.en_stock
  return (
    <li>
      <div className="stock-entrepot-tete">
        <Lien to={`/entrepots/${entrepot.id}`}>{entrepot.nom}</Lien>
        <span>
          <strong>{formatNombre.format(total)}</strong> <span className="muet petit-texte">disponibles</span>
        </span>
      </div>
      <div className="barre-types" aria-hidden="true">
        {total === 0 ? (
          <span className="vide" />
        ) : (
          TYPES_DECODEUR.filter((t) => entrepot.par_type[t.cle].en_stock > 0).map((t) => (
            <span
              key={t.cle}
              className={`type-${t.cle.toLowerCase()}`}
              style={{ flexGrow: entrepot.par_type[t.cle].en_stock }}
              title={`${t.libelle} : ${formatNombre.format(entrepot.par_type[t.cle].en_stock)}`}
            />
          ))
        )}
      </div>
      <p className="stock-entrepot-detail">
        {TYPES_DECODEUR.map((t) => (
          <span key={t.cle}>
            <i className={`point type-${t.cle.toLowerCase()}`} />
            {t.libelle} <b>{formatNombre.format(entrepot.par_type[t.cle].en_stock)}</b>
            {bas.includes(t.cle) && <span className="pastille ambre">Stock bas</span>}
          </span>
        ))}
        {entrepot.reserves > 0 && <span className="muet">{formatNombre.format(entrepot.reserves)} réservés</span>}
      </p>
    </li>
  )
}

function AFaire(props: { vers: string; libelle: string; valeur: number | string; attention?: boolean; detail?: string }) {
  return (
    <li>
      <Lien to={props.vers}>
        <span>
          {props.libelle}
          {props.detail && <span className="muet petit-texte a-faire-detail">{props.detail}</span>}
        </span>
        <span className={props.attention ? 'pastille ambre' : 'pastille gris'}>
          {typeof props.valeur === 'number' ? formatNombre.format(props.valeur) : props.valeur}
        </span>
      </Lien>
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
