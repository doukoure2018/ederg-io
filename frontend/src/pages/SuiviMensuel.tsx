import { useCallback, useEffect, useState, type FormEvent } from 'react'
import Lien from '../components/Lien'
import { api, COLONNES_MENSUEL, SANS_OBJECTIF, droits, formatDate, formatNombre, messageErreur, type ChiffresMensuels, type CleMensuel, type CodeSignal, type ObjectifPdv, type ObjectifsPdv, type SuiviMensuel as Suivi } from '../api'
import { useAuth } from '../auth'
import Pagine from '../components/Pagination'
import BoutonExport from '../components/BoutonExport'
import Modale from '../components/Modale'

const moisDe = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
const CE_MOIS = () => moisDe(new Date())

function decaler(mois: string, pas: number) {
  const [a, m] = mois.split('-').map(Number)
  return moisDe(new Date(a, m - 1 + pas, 1))
}

const NOM_MOIS = new Intl.DateTimeFormat('fr-FR', { month: 'long', year: 'numeric' })
const nomMois = (mois: string) => {
  const [a, m] = mois.split('-').map(Number)
  return NOM_MOIS.format(new Date(a, m - 1, 1))
}
const JOUR = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: '2-digit', month: '2-digit' })
const jourDe = (iso: string) => {
  const [a, m, j] = iso.split('-').map(Number)
  return JOUR.format(new Date(a, m - 1, j))
}

const valeur = (n: number | null | undefined) => (n == null ? '' : formatNombre.format(n))

type Onglet = 'jours' | 'pdv'

/** Regroupe les jours sans rapport qui se suivent : « du 01 au 18 » tient en une ligne au lieu de dix-huit. */
function regrouper(jours: Suivi['jours']) {
  const blocs: ({ type: 'jour'; jour: Suivi['jours'][number] } | { type: 'trou'; du: string; au: string; nombre: number })[] = []
  for (const j of jours) {
    const dernier = blocs[blocs.length - 1]
    if (j.chiffres) blocs.push({ type: 'jour', jour: j })
    else if (dernier?.type === 'trou') {
      dernier.au = j.jour
      dernier.nombre += 1
    } else blocs.push({ type: 'trou', du: j.jour, au: j.jour, nombre: 1 })
  }
  return blocs
}

const COURT = new Intl.DateTimeFormat('fr-FR', { day: '2-digit', month: '2-digit' })
const court = (iso: string) => {
  const [a, m, j] = iso.split('-').map(Number)
  return COURT.format(new Date(a, m - 1, j))
}
const isoLocal = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

/** Le tableau du mois : une ligne par jour, comparé aux objectifs saisis par le responsable commercial. */
export default function SuiviMensuel() {
  const [mois, setMois] = useState(CE_MOIS())
  const [suivi, setSuivi] = useState<Suivi | null>(null)
  const [erreur, setErreur] = useState('')
  const [edition, setEdition] = useState(false)
  const [message, setMessage] = useState('')
  const [parPdv, setParPdv] = useState<ObjectifsPdv | null>(null)
  const [onglet, setOnglet] = useState<Onglet>('jours')
  const { utilisateur } = useAuth()
  // Seul le responsable commercial (ou l'administrateur) saisit les objectifs ; les autres les lisent.
  const saisit = !!utilisateur && droits(utilisateur.role).objectifs
  const importe = !!utilisateur && droits(utilisateur.role).reseau

  const charger = useCallback(async () => {
    try {
      const [nouveau, pdvs] = await Promise.all([
        api<Suivi>(`/api/suivi-mensuel/${mois}`),
        api<ObjectifsPdv>(`/api/suivi-mensuel/${mois}/points-de-vente`),
      ])
      setSuivi(nouveau)
      setParPdv(pdvs)
      setErreur('')
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }, [mois])

  useEffect(() => {
    setSuivi(null)
    setParPdv(null)
    setMessage('')
    charger()
  }, [charger])

  const suivis = suivi ? COLONNES_MENSUEL.filter((c) => suivi.objectifs[c.cle] != null) : []
  const enCours = mois === CE_MOIS()
  const [annee, numero] = mois.split('-').map(Number)
  const joursDuMois = new Date(annee, numero, 0).getDate()
  const aujourdHui = isoLocal(new Date())

  // Le calendrier du mois : chaque jour est couvert par un rapport, manquant, ou pas encore arrivé.
  // Le rapport d'une journée arrive le lendemain : aujourd'hui n'est donc jamais « manquant ».
  const couverts = new Set((suivi?.jours ?? []).filter((j) => j.chiffres).map((j) => j.jour))
  const calendrier = Array.from({ length: joursDuMois }, (_, i) => {
    const iso = `${mois}-${String(i + 1).padStart(2, '0')}`
    return { iso, numero: i + 1, etat: couverts.has(iso) ? 'couvert' : iso >= aujourdHui ? 'a-venir' : 'manquant' }
  })
  const nbCouverts = calendrier.filter((j) => j.etat === 'couvert').length
  const manquants = calendrier.filter((j) => j.etat === 'manquant')
  const trous = regrouper(manquants.length ? (suivi?.jours ?? []).filter((j) => j.jour < aujourdHui) : []).filter((b) => b.type === 'trou')
  const complet = nbCouverts === joursDuMois
  // Jours qui restent dans le mois en cours, aujourd'hui compris : sert au rythme à tenir.
  const joursRestants = enCours ? joursDuMois - new Date().getDate() + 1 : 0

  return (
    <>
      <div className="titre-page">
        <h1>Suivi mensuel</h1>
        <div className="actions-titre">
          <BoutonExport chemin={onglet === 'pdv' ? `/api/exports/objectifs-pdv?mois=${mois}` : `/api/exports/suivi-mensuel?mois=${mois}`} />
          {saisit && (
            <button className="bouton principal" onClick={() => setEdition(true)} disabled={!suivi}>
              {suivi?.objectifs_definis ? 'Modifier les objectifs' : 'Définir les objectifs'}
            </button>
          )}
        </div>
      </div>

      <div className="filtres choix-mois">
        <button type="button" className="bouton discret petit" aria-label="Mois précédent" onClick={() => setMois(decaler(mois, -1))}>
          ‹
        </button>
        <input type="month" aria-label="Mois" value={mois} max={CE_MOIS()} onChange={(e) => e.target.value && setMois(e.target.value)} />
        <button type="button" className="bouton discret petit" aria-label="Mois suivant" disabled={enCours} onClick={() => setMois(decaler(mois, 1))}>
          ›
        </button>
        {!enCours && (
          <button type="button" className="lien" onClick={() => setMois(CE_MOIS())}>
            Revenir au mois en cours
          </button>
        )}
      </div>

      {erreur && (
        <p className="alerte" role="alert">
          {erreur}{' '}
          <button className="lien" onClick={charger}>
            Réessayer
          </button>
        </p>
      )}
      {message && (
        <p className="succes" role="status">
          {message}
        </p>
      )}
      {suivi === null && !erreur && <p className="muet">Chargement…</p>}

      {suivi && (
        <>
          <section className="carte couverture" aria-label="Rapports importés ce mois">
            <div className="couverture-tete">
              <p>
                <strong>
                  {nbCouverts} jour{nbCouverts > 1 ? 's' : ''} sur {joursDuMois}
                </strong>{' '}
                couvert{nbCouverts > 1 ? 's' : ''} par un rapport Canal+
              </p>
              <p className="couverture-legende">
                <span>
                  <i className="couvert" /> importé
                </span>
                <span>
                  <i className="manquant" /> manquant
                </span>
                {enCours && (
                  <span>
                    <i className="a-venir" /> à venir
                  </span>
                )}
              </p>
            </div>
            <ol className="calendrier-mois">
              {calendrier.map((j) => (
                <li
                  key={j.iso}
                  className={j.etat}
                  title={`${jourDe(j.iso)} : ${j.etat === 'couvert' ? 'rapport importé' : j.etat === 'manquant' ? 'rapport manquant' : 'à venir'}`}
                >
                  {j.numero}
                </li>
              ))}
            </ol>
            {manquants.length > 0 ? (
              <p className="couverture-manque">
                <strong>
                  {manquants.length} jour{manquants.length > 1 ? 's' : ''} sans rapport
                </strong>{' '}
                :{' '}
                {trous
                  .map((t) => (t.type === 'trou' ? (t.nombre === 1 ? `le ${court(t.du)}` : `du ${court(t.du)} au ${court(t.au)}`) : ''))
                  .join(', ')}
                . Tant qu’ils manquent, le réalisé et les pourcentages sont sous-estimés.{' '}
                {importe && <Lien to="/rapports">Importer les rapports</Lien>}
              </p>
            ) : (
              <p className="muet petit-texte couverture-manque">
                {complet ? 'Le mois est entièrement importé.' : 'Tous les rapports attendus à ce jour sont importés.'}
              </p>
            )}
          </section>

          {!suivi.objectifs_definis && (
            <p className="alerte ambre" role="status">
              {saisit ? (
                <>
                  Les objectifs de {nomMois(mois)} ne sont pas encore définis.{' '}
                  <button className="lien" onClick={() => setEdition(true)}>
                    Définir les objectifs
                  </button>
                </>
              ) : (
                <>
                  <strong>Les objectifs de {nomMois(mois)} n’ont pas encore été renseignés par le responsable commercial.</strong>{' '}
                  Le réalisé est affiché ; le reste à faire et les pourcentages apparaîtront dès qu’il les aura saisis.
                </>
              )}
            </p>
          )}

          {suivis.length > 0 && (
            <div className="objectifs-mois">
              {suivis.map((c) => {
                const objectif = suivi.objectifs[c.cle]!
                const realise = suivi.realise[c.cle] ?? 0
                const reste = suivi.reste[c.cle] ?? 0
                const pct = suivi.pourcentage[c.cle] ?? 0
                // Ce que donnerait le mois entier au rythme des jours importés.
                const projection = nbCouverts > 0 && !complet ? Math.round((realise / nbCouverts) * joursDuMois) : null
                const pctProjection = projection != null && objectif > 0 ? Math.round((100 * projection) / objectif) : null
                return (
                  <section key={c.cle} aria-label={c.libelle}>
                    <h2>{c.libelle}</h2>
                    <p className="objectif-chiffre">
                      <strong>{pct} %</strong>
                      <span>
                        {formatNombre.format(realise)} sur {formatNombre.format(objectif)}
                      </span>
                    </p>
                    <div
                      className={`jauge${pct >= 100 ? ' atteinte' : ''}`}
                      role="progressbar"
                      aria-valuenow={Math.min(pct, 100)}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label={`${c.libelle} : ${pct} % de l’objectif`}
                    >
                      <i style={{ width: `${Math.min(pct, 100)}%` }} />
                    </div>
                    <p className="muet petit-texte">
                      {reste === 0
                        ? 'Objectif atteint.'
                        : enCours && joursRestants > 0
                          ? `Reste ${formatNombre.format(reste)} : environ ${formatNombre.format(Math.ceil(reste / joursRestants))} par jour sur les ${joursRestants} jour(s) qui restent.`
                          : `Reste ${formatNombre.format(reste)}.`}
                    </p>
                    {projection != null && pctProjection != null && reste > 0 && (
                      <p className={`projection ${pctProjection >= 100 ? 'bonne' : 'basse'}`}>
                        Au rythme des {nbCouverts} jour{nbCouverts > 1 ? 's' : ''} importé{nbCouverts > 1 ? 's' : ''} :{' '}
                        <strong>
                          {formatNombre.format(projection)} sur le mois, soit {pctProjection}&nbsp;%
                        </strong>
                      </p>
                    )}
                  </section>
                )
              })}
            </div>
          )}

          <div className="onglets-page">
            <div className="segments" role="tablist" aria-label="Présentation">
              <button role="tab" aria-selected={onglet === 'jours'} className={onglet === 'jours' ? 'actif' : undefined} onClick={() => setOnglet('jours')}>
                Jour par jour
              </button>
              <button role="tab" aria-selected={onglet === 'pdv'} className={onglet === 'pdv' ? 'actif' : undefined} onClick={() => setOnglet('pdv')}>
                Par point de vente{parPdv ? ` (${parPdv.points_de_vente.length})` : ''}
                {parPdv && parPdv.points_de_vente.some((p) => p.satellite.signaux.length > 0) && (
                  <span className="pastille ambre">{parPdv.points_de_vente.filter((p) => p.satellite.signaux.length > 0).length} à revoir</span>
                )}
              </button>
            </div>
            <p className="muet petit-texte">
              {suivi.objectifs_definis && suivi.objectifs_par && suivi.objectifs_le
                ? `Objectifs saisis par ${suivi.objectifs_par} le ${formatDate.format(new Date(suivi.objectifs_le))}.`
                : 'Les objectifs du mois sont saisis par le responsable commercial.'}
            </p>
          </div>

          {onglet === 'jours' && (
            <>
              <div className="tableau-defilant">
                <table className="tableau en-grille suivi-mensuel">
                  <thead>
                    <tr>
                      <th>Désignation</th>
                      {COLONNES_MENSUEL.map((c) => (
                        <th key={c.cle} className="nombre" title={`${c.libelle} (${c.aide})`}>
                          {c.court}
                        </th>
                      ))}
                    </tr>
                    <tr className="ligne-objectif">
                      <th>Objectif</th>
                      {COLONNES_MENSUEL.map((c) => (
                        <td key={c.cle} className="nombre">
                          {valeur(suivi.objectifs[c.cle])}
                        </td>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {regrouper(suivi.jours.filter((j) => j.chiffres || j.jour < aujourdHui)).map((b) =>
                      b.type === 'jour' ? (
                        <tr key={b.jour.jour}>
                          <td data-libelle="Jour">
                            <Lien to={`/rapports/${b.jour.import_id}`}>{jourDe(b.jour.jour)}</Lien>
                          </td>
                          {COLONNES_MENSUEL.map((c) => (
                            <td key={c.cle} data-libelle={c.court} className="nombre">
                              {b.jour.chiffres![c.cle] === 0 ? <span className="muet">0</span> : valeur(b.jour.chiffres![c.cle])}
                            </td>
                          ))}
                        </tr>
                      ) : (
                        <tr key={b.du} className="jour-sans-rapport">
                          <td data-libelle="Jours">{b.nombre === 1 ? jourDe(b.du) : `${court(b.du)} au ${court(b.au)}`}</td>
                          <td colSpan={COLONNES_MENSUEL.length} className="muet">
                            {b.nombre === 1 ? 'Rapport non importé' : `${b.nombre} jours sans rapport importé`}
                          </td>
                        </tr>
                      ),
                    )}
                    {enCours && !couverts.has(aujourdHui) && (
                      <tr className="jour-sans-rapport">
                        <td data-libelle="Jour">{jourDe(aujourdHui)}</td>
                        <td colSpan={COLONNES_MENSUEL.length} className="muet">
                          Aujourd’hui : le rapport arrive demain
                        </td>
                      </tr>
                    )}
                  </tbody>
                  <tfoot>
                    <tr className="ligne-realise">
                      <td>
                        <strong>Réalisé</strong>
                      </td>
                      {COLONNES_MENSUEL.map((c) => (
                        <td key={c.cle} className="nombre">
                          <strong>{valeur(suivi.realise[c.cle])}</strong>
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td>
                        <strong>Reste à réaliser</strong>
                      </td>
                      {COLONNES_MENSUEL.map((c) => (
                        <td key={c.cle} className="nombre">
                          {valeur(suivi.reste[c.cle])}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td>
                        <strong>% de l’objectif</strong>
                      </td>
                      {COLONNES_MENSUEL.map((c) => (
                        <td key={c.cle} className="nombre">
                          {suivi.pourcentage[c.cle] != null ? <strong>{suivi.pourcentage[c.cle]} %</strong> : ''}
                        </td>
                      ))}
                    </tr>
                  </tfoot>
                </table>
              </div>
              <p className="muet petit-texte">
                Colonnes VAD :{' '}
                {suivi.points_de_vente_vad.length > 0
                  ? suivi.points_de_vente_vad.join(', ')
                  : 'aucun point de vente n’est marqué VAD (à cocher dans la fiche du point de vente)'}
                .
              </p>
            </>
          )}

          {onglet === 'pdv' && parPdv && (
            <ObjectifsParPdv donnees={parPdv} mois={mois} saisit={saisit} importe={importe} rythme={joursDuMois > 0 ? nbCouverts / joursDuMois : 0} joursCouverts={nbCouverts} onChange={setParPdv} />
          )}
        </>
      )}

      {edition && suivi && (
        <FormulaireObjectifs
          mois={mois}
          objectifs={suivi.objectifs}
          onFermer={() => setEdition(false)}
          onEnregistre={(nouveau) => {
            setSuivi(nouveau)
            setEdition(false)
            // Les objectifs par point de vente découlent des objectifs du mois : ils sont recalculés.
            charger()
            setMessage(`Objectifs de ${nomMois(mois)} enregistrés.`)
          }}
        />
      )}
    </>
  )
}

const taux = (realise: number, objectif: number | null) => (objectif ? (100 * realise) / objectif : null)

type Filtre = 'tous' | 'ajuster' | 'avance' | 'retard' | 'sans'
type Tri = 'objectif' | 'reabo-haut' | 'reabo-bas' | 'recrut-haut' | 'recrut-bas'

/** Avancement d'un point de vente : le pourcentage, une barre, et un repère là où il devrait être à ce jour. */
function Avancement({ realise, objectif, rythme }: { realise: number; objectif: number | null; rythme: number }) {
  const t = taux(realise, objectif)
  if (t == null) return <span className="muet">—</span>
  const enAvance = t >= 100 * rythme
  return (
    <span className="avancement" title={`${Math.round(t)} % de l’objectif ; attendu à ce jour : ${Math.round(100 * rythme)} %`}>
      <span className="avancement-barre" aria-hidden="true">
        <i className={t >= 100 ? 'atteint' : enAvance ? 'avance' : 'retard'} style={{ width: `${Math.min(t, 100)}%` }} />
        {rythme > 0 && rythme < 1 && <b style={{ left: `${100 * rythme}%` }} />}
      </span>
      <span>{t > 300 ? '> 300' : Math.round(t)}&nbsp;%</span>
    </span>
  )
}

const SIGNAL: Record<CodeSignal, { libelle: string; couleur: string; aide: string }> = {
  TROP_BAS: { libelle: 'Objectif trop bas', couleur: 'ambre', aide: 'Le réalisé dépasse déjà l’objectif d’au moins la moitié : le mois de référence était creux.' },
  SANS_OBJECTIF: { libelle: 'Sans objectif mais actif', couleur: 'ambre', aide: 'Rien le mois passé, donc un objectif de 0, mais le point de vente vend ce mois-ci.' },
  TROP_HAUT: { libelle: 'Objectif trop haut', couleur: 'rouge', aide: 'Le point de vente fait moins du tiers de l’avancement du réseau : il s’est arrêté, ou son objectif est trop élevé.' },
  REFERENCE_INHABITUELLE: { libelle: 'Mois de référence inhabituel', couleur: 'gris', aide: 'Le mois de référence est au moins trois fois au-dessus ou en dessous des mois d’avant.' },
}
const MESURE = { recrut: 'recrutements', reabo: 'réabonnements' } as const

/** L'objectif retenu ; s'il a été ajusté, l'objectif calculé reste visible, barré. */
function Objectif({ calcule, retenu, ajuste }: { calcule: number | null; retenu: number | null; ajuste: boolean }) {
  if (retenu == null) return <strong>—</strong>
  return (
    <>
      {ajuste && calcule != null && calcule !== retenu && <s className="objectif-calcule">{formatNombre.format(calcule)}</s>}
      <strong className={ajuste ? 'objectif-ajuste' : undefined}>{formatNombre.format(retenu)}</strong>
    </>
  )
}

/**
 * L'objectif de chaque point de vente, selon la règle du classeur « calcul objectif » :
 * sa part dans le réalisé du mois précédent, appliquée à l'objectif global du mois.
 */
function ObjectifsParPdv(props: { donnees: ObjectifsPdv; mois: string; saisit: boolean; importe: boolean; rythme: number; joursCouverts: number; onChange: (d: ObjectifsPdv) => void }) {
  const { donnees, mois, saisit, importe, rythme } = props
  const [recherche, setRecherche] = useState('')
  const [filtre, setFiltre] = useState<Filtre>('tous')
  const [tri, setTri] = useState<Tri>('objectif')
  const [volet, setVolet] = useState<'satellite' | 'tnt'>('satellite')
  const [aAjuster, setAAjuster] = useState<ObjectifPdv | null>(null)
  const v = donnees[volet]
  const nomVolet = volet === 'satellite' ? 'satellite' : 'TNT'
  const reference = nomMois(donnees.mois_reference.slice(0, 7))
  const incomplet = donnees.reference_jours_importes < donnees.reference_jours
  const sansObjectif = v.objectif_recrut == null && v.objectif_reabo == null

  // « Dans le rythme » : le point de vente a fait au moins la part de son objectif qui correspond aux jours importés.
  const dansLeRythme = (p: ObjectifsPdv['points_de_vente'][number]) => {
    const t = taux(p[volet].realise_reabo, p[volet].objectif_reabo)
    return t != null && t >= 100 * rythme
  }
  const avecObjectif = donnees.points_de_vente.filter((p) => p[volet].objectif_reabo)
  const nbAvance = avecObjectif.filter(dansLeRythme).length
  const nbSans = donnees.points_de_vente.length - avecObjectif.length
  const nbARevoir = donnees.points_de_vente.filter((p) => p[volet].signaux.length > 0).length
  const nbAjustes = donnees.points_de_vente.filter((p) => p[volet].ajuste_recrut || p[volet].ajuste_reabo).length
  // Ce que les points de vente portent ensemble, à comparer à l'objectif global.
  const reparti = (sorte: 'recrut' | 'reabo') => donnees.points_de_vente.reduce((total, p) => total + (p[volet][`objectif_${sorte}`] ?? 0), 0)

  const cherche = recherche.trim().toLowerCase()
  const lignes = donnees.points_de_vente
    .filter((p) => !cherche || (p.nom ?? '').toLowerCase().includes(cherche) || p.numdist.includes(cherche) || (p.localite ?? '').toLowerCase().includes(cherche))
    .filter((p) => (filtre === 'tous' ? true : filtre === 'ajuster' ? p[volet].signaux.length > 0 : filtre === 'sans' ? !p[volet].objectif_reabo : !!p[volet].objectif_reabo && dansLeRythme(p) === (filtre === 'avance')))
  // L'ordre reçu est celui du satellite : côté TNT, on reclasse sur le réalisé TNT du mois passé.
  if (tri === 'objectif' && volet === 'tnt') {
    lignes.sort((x, y) => y.tnt.reference_reabo - x.tnt.reference_reabo || y.tnt.reference_recrut - x.tnt.reference_recrut)
  }
  if (tri !== 'objectif') {
    const reabo = tri.startsWith('reabo')
    const sens = tri.endsWith('haut') ? -1 : 1
    const cle = (p: ObjectifsPdv['points_de_vente'][number]) =>
      reabo ? taux(p[volet].realise_reabo, p[volet].objectif_reabo) : taux(p[volet].realise_recrut, p[volet].objectif_recrut)
    // Les points de vente sans objectif vont toujours à la fin.
    lignes.sort((a, b) => {
      const [x, y] = [cle(a), cle(b)]
      return x == null ? 1 : y == null ? -1 : sens * (x - y)
    })
  }
  const somme = (cle: 'reference_recrut' | 'objectif_recrut' | 'realise_recrut' | 'reference_reabo' | 'objectif_reabo' | 'realise_reabo') =>
    lignes.reduce((total, p) => total + (p[volet][cle] ?? 0), 0)

  return (
    <section className="objectifs-pdv">
      <div className="segments" role="group" aria-label="Satellite ou TNT">
        <button className={volet === 'satellite' ? 'actif' : undefined} onClick={() => setVolet('satellite')}>
          Satellite
        </button>
        <button className={volet === 'tnt' ? 'actif' : undefined} onClick={() => setVolet('tnt')}>
          TNT
        </button>
      </div>
      <p className="muet">
        Objectif d’un point de vente = son réalisé de {reference} ÷ l’objectif global de {reference} × l’objectif
        global de {nomMois(mois)}. C’est la règle du classeur « calcul objectif » : satellite et TNT sont calculés à
        part, recrutements et réabonnements aussi.
      </p>
      <dl className="chiffres">
        {(['recrut', 'reabo'] as const).map((sorte) => {
          const libelle = sorte === 'recrut' ? 'Recrutements' : 'Réabonnements'
          const objectif = v[`objectif_${sorte}`]
          const diviseur = v[`diviseur_${sorte}`]
          const total = v[`total_reference_${sorte}`]
          return (
            <div key={sorte}>
              <dt>
                {libelle} {nomVolet}
              </dt>
              <dd>{objectif == null ? '—' : formatNombre.format(objectif)}</dd>
              <small className="muet">
                objectif de {nomMois(mois)}
                <br />
                {reference} : {formatNombre.format(total)} réalisés
                {v[`diviseur_${sorte}_est_objectif`] && diviseur != null ? ` sur un objectif de ${formatNombre.format(diviseur)}` : ''}
                {objectif != null && (
                  <>
                    <br />
                    réparti entre les points de vente : {formatNombre.format(reparti(sorte))}
                    {reparti(sorte) !== objectif &&
                      (reparti(sorte) < objectif
                        ? ` — reste ${formatNombre.format(objectif - reparti(sorte))} à répartir`
                        : ` — ${formatNombre.format(reparti(sorte) - objectif)} de plus que l’objectif`)}
                  </>
                )}
              </small>
            </div>
          )
        })}
      </dl>
      {!sansObjectif && (!v.diviseur_recrut_est_objectif || !v.diviseur_reabo_est_objectif) && (
        <p className="alerte ambre" role="status">
          <strong>L’objectif {nomVolet} de {reference} n’est pas saisi{v.diviseur_recrut_est_objectif || v.diviseur_reabo_est_objectif ? ' en entier' : ''}.</strong>{' '}
          À défaut, le réalisé de chaque point de vente est divisé par le réalisé de tout le réseau. Pour appliquer la
          règle du classeur, {saisit ? `saisissez les objectifs de ${reference}` : `le responsable commercial doit saisir les objectifs de ${reference}`}{' '}
          (revenez au mois précédent avec la flèche, puis « Définir les objectifs »).
        </p>
      )}
      {donnees.reference_jours_importes === 0 ? (
        <p className="alerte" role="alert">
          Aucun rapport de {reference} n’est importé : les objectifs par point de vente ne peuvent pas être calculés.
          Importez les rapports de {reference} (journaliers, hebdomadaires ou le rapport du mois).{' '}
          {importe && <Lien to="/rapports">Importer les rapports</Lien>}
        </p>
      ) : (
        incomplet && (
          <p className="alerte ambre" role="status">
            <strong>
              Le mois de {reference} n’est couvert que {donnees.reference_jours_importes} jour(s) sur {donnees.reference_jours}.
            </strong>{' '}
            La répartition entre points de vente est calculée sur cette base incomplète : importez les rapports
            manquants pour qu’elle soit juste. {importe && <Lien to="/rapports">Importer les rapports</Lien>}
          </p>
        )
      )}
      {sansObjectif && (
        <p className="alerte ambre" role="status">
          {saisit
            ? `Saisissez les objectifs de ${nomMois(mois)} : ils seront répartis ici entre les points de vente.`
            : `Les objectifs de ${nomMois(mois)} n’ont pas encore été renseignés par le responsable commercial : seuls le réalisé du mois passé et celui du mois sont affichés.`}
        </p>
      )}

      {nbARevoir > 0 && (
        <p className="alerte ambre a-revoir-bandeau" role="status">
          <strong>
            {nbARevoir} objectif{nbARevoir > 1 ? 's' : ''} {nomVolet} à revoir.
          </strong>{' '}
          Le calcul part du seul mois de {reference} : un point de vente qui a eu un mois creux reçoit un objectif trop
          bas, et inversement. Les lignes concernées sont colorées.{' '}
          {saisit ? 'Le bouton « Ajuster » de chaque ligne corrige son objectif.' : 'Le responsable commercial peut ajuster ces objectifs.'}{' '}
          {filtre !== 'ajuster' && (
            <button type="button" className="lien" onClick={() => setFiltre('ajuster')}>
              Voir ces points de vente
            </button>
          )}
        </p>
      )}
      {nbAjustes > 0 && (
        <p className="muet petit-texte">
          {nbAjustes} objectif{nbAjustes > 1 ? 's' : ''} ajusté{nbAjustes > 1 ? 's' : ''} à la main : l’objectif calculé reste affiché, barré.
        </p>
      )}
      {donnees.mois_de_comparaison.length === 0 && !sansObjectif && (
        <p className="muet petit-texte">
          Pour signaler un mois de référence inhabituel dès le début du mois, importez aussi le mois d’avant{' '}
          {reference} (en entier, comme rapport d’historique).
        </p>
      )}
      <div className="filtres">
        <input
          type="search"
          aria-label="Chercher un point de vente"
          placeholder="Chercher un point de vente…"
          value={recherche}
          onChange={(e) => setRecherche(e.target.value)}
        />
        {!sansObjectif && (
          <>
            <div className="segments" role="group" aria-label="Avancement">
              <button className={filtre === 'tous' ? 'actif' : undefined} onClick={() => setFiltre('tous')}>
                Tous ({donnees.points_de_vente.length})
              </button>
              {nbARevoir > 0 && (
                <button className={filtre === 'ajuster' ? 'actif' : undefined} onClick={() => setFiltre('ajuster')}>
                  À ajuster ({nbARevoir})
                </button>
              )}
              <button className={filtre === 'avance' ? 'actif' : undefined} onClick={() => setFiltre('avance')}>
                Dans le rythme ({nbAvance})
              </button>
              <button className={filtre === 'retard' ? 'actif' : undefined} onClick={() => setFiltre('retard')}>
                En retard ({avecObjectif.length - nbAvance})
              </button>
              {nbSans > 0 && (
                <button className={filtre === 'sans' ? 'actif' : undefined} onClick={() => setFiltre('sans')}>
                  Sans objectif ({nbSans})
                </button>
              )}
            </div>
            <select aria-label="Trier" value={tri} onChange={(e) => setTri(e.target.value as Tri)}>
              <option value="objectif">Trier : plus gros objectif</option>
              <option value="reabo-haut">Réabonnements : meilleur %</option>
              <option value="reabo-bas">Réabonnements : plus faible %</option>
              <option value="recrut-haut">Recrutements : meilleur %</option>
              <option value="recrut-bas">Recrutements : plus faible %</option>
            </select>
          </>
        )}
      </div>
      {!sansObjectif && (
        <p className="muet petit-texte">
          « Dans le rythme » : le point de vente a déjà fait au moins {Math.round(100 * rythme)}&nbsp;% de son objectif de
          réabonnement {nomVolet}, soit la part du mois couverte par les {props.joursCouverts} jour(s) importé(s). Le trait
          vertical sur chaque barre marque ce repère.
        </p>
      )}
      {lignes.length === 0 ? (
        <p className="vide">Aucun point de vente ne correspond.</p>
      ) : (
        <Pagine lignes={lignes}>
          {(lignesPage) => (
            <div className="tableau-defilant">
              <table className="tableau tableau-objectifs">
                <thead>
                  <tr className="groupes">
                    <th rowSpan={2}>Point de vente</th>
                    <th colSpan={4}>Recrutements</th>
                    <th colSpan={4}>Réabonnements</th>
                  </tr>
                  <tr>
                    <th className="nombre debut-groupe">{reference}</th>
                    <th className="nombre">Objectif</th>
                    <th className="nombre">Réalisé</th>
                    <th>Avancement</th>
                    <th className="nombre debut-groupe">{reference}</th>
                    <th className="nombre">Objectif</th>
                    <th className="nombre">Réalisé</th>
                    <th>Avancement</th>
                  </tr>
                </thead>
                <tbody>
                  {lignesPage.map((p) => (
                    <tr key={p.numdist} className={p[volet].signaux.length > 0 ? `a-revoir ${p[volet].signaux.some((s) => s.code === 'TROP_HAUT') ? 'rouge' : ''}` : undefined}>
                      <td data-libelle="Nom">
                        {p.pdv_id ? <Lien to={`/points-de-vente/${p.pdv_id}`}>{p.nom}</Lien> : <strong>{p.nom ?? p.numdist}</strong>}
                        <div className="muet petit-texte">
                          N° {p.numdist}
                          {p.localite ? ` · ${p.localite}` : ''}
                          {p.pdv_id ? '' : ' · absent de la liste'}
                        </div>
                        {(p[volet].signaux.length > 0 || p.ajustement || saisit) && (
                          <div className="signaux">
                            {p[volet].signaux.map((s) => (
                              <span key={s.code + s.mesure} className={`pastille ${SIGNAL[s.code].couleur}`} title={SIGNAL[s.code].aide}>
                                {SIGNAL[s.code].libelle} · {MESURE[s.mesure]}
                              </span>
                            ))}
                            {p.ajustement && (p[volet].ajuste_recrut || p[volet].ajuste_reabo) && (
                              <span className="muet petit-texte">
                                Ajusté{p.ajustement.par ? ` par ${p.ajustement.par}` : ''} le {formatDate.format(new Date(p.ajustement.le))} : «&nbsp;{p.ajustement.motif}&nbsp;»
                              </span>
                            )}
                            {saisit && !sansObjectif && (
                              <button type="button" className="bouton discret petit" onClick={() => setAAjuster(p)}>
                                {p.ajustement ? 'Modifier l’ajustement' : 'Ajuster'}
                              </button>
                            )}
                          </div>
                        )}
                      </td>
                      <td data-libelle={`Recrutements ${reference}`} className="nombre debut-groupe">
                        {formatNombre.format(p[volet].reference_recrut)}
                      </td>
                      <td data-libelle="Objectif recrutements" className="nombre">
                        <Objectif calcule={p[volet].calcule_recrut} retenu={p[volet].objectif_recrut} ajuste={p[volet].ajuste_recrut} />
                      </td>
                      <td data-libelle="Recrutements réalisés" className="nombre">
                        {formatNombre.format(p[volet].realise_recrut)}
                      </td>
                      <td data-libelle="Avancement recrutements">
                        <Avancement realise={p[volet].realise_recrut} objectif={p[volet].objectif_recrut} rythme={rythme} />
                      </td>
                      <td data-libelle={`Réabonnements ${reference}`} className="nombre debut-groupe">
                        {formatNombre.format(p[volet].reference_reabo)}
                      </td>
                      <td data-libelle="Objectif réabonnements" className="nombre">
                        <Objectif calcule={p[volet].calcule_reabo} retenu={p[volet].objectif_reabo} ajuste={p[volet].ajuste_reabo} />
                      </td>
                      <td data-libelle="Réabonnements réalisés" className="nombre">
                        {formatNombre.format(p[volet].realise_reabo)}
                      </td>
                      <td data-libelle="Avancement réabonnements">
                        <Avancement realise={p[volet].realise_reabo} objectif={p[volet].objectif_reabo} rythme={rythme} />
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="ligne-realise">
                    <td>
                      <strong>Total des {lignes.length} point(s) de vente</strong>
                    </td>
                    <td className="nombre debut-groupe">{formatNombre.format(somme('reference_recrut'))}</td>
                    <td className="nombre">
                      <strong>{sansObjectif ? '—' : formatNombre.format(somme('objectif_recrut'))}</strong>
                    </td>
                    <td className="nombre">{formatNombre.format(somme('realise_recrut'))}</td>
                    <td>
                      <Avancement realise={somme('realise_recrut')} objectif={somme('objectif_recrut') || null} rythme={rythme} />
                    </td>
                    <td className="nombre debut-groupe">{formatNombre.format(somme('reference_reabo'))}</td>
                    <td className="nombre">
                      <strong>{sansObjectif ? '—' : formatNombre.format(somme('objectif_reabo'))}</strong>
                    </td>
                    <td className="nombre">{formatNombre.format(somme('realise_reabo'))}</td>
                    <td>
                      <Avancement realise={somme('realise_reabo')} objectif={somme('objectif_reabo') || null} rythme={rythme} />
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          )}
        </Pagine>
      )}
      {aAjuster && (
        <FormulaireAjustement
          pdv={aAjuster}
          mois={mois}
          reference={reference}
          onFermer={() => setAAjuster(null)}
          onEnregistre={(d) => {
            setAAjuster(null)
            props.onChange(d)
          }}
        />
      )}
    </section>
  )
}

const CHAMPS_AJUSTEMENT = [
  { cle: 'recrut_sat', volet: 'satellite', sorte: 'recrut', libelle: 'Recrutements satellite' },
  { cle: 'reabo_sat', volet: 'satellite', sorte: 'reabo', libelle: 'Réabonnements satellite' },
  { cle: 'recrut_tnt', volet: 'tnt', sorte: 'recrut', libelle: 'Recrutements TNT' },
  { cle: 'reabo_tnt', volet: 'tnt', sorte: 'reabo', libelle: 'Réabonnements TNT' },
] as const

/** Le responsable commercial corrige l'objectif d'un point de vente pour le mois ; un champ vide garde le calcul. */
function FormulaireAjustement(props: { pdv: ObjectifPdv; mois: string; reference: string; onFermer: () => void; onEnregistre: (d: ObjectifsPdv) => void }) {
  const { pdv } = props
  const [saisie, setSaisie] = useState<Record<string, string>>(() =>
    Object.fromEntries(CHAMPS_AJUSTEMENT.map((c) => [c.cle, pdv[c.volet][`ajuste_${c.sorte}`] ? String(pdv[c.volet][`objectif_${c.sorte}`] ?? '') : ''])),
  )
  const [motif, setMotif] = useState(pdv.ajustement?.motif ?? '')
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)
  const chemin = `/api/suivi-mensuel/${props.mois}/points-de-vente/${encodeURIComponent(pdv.numdist)}/objectif`

  async function envoyer(method: 'PUT' | 'DELETE', body?: unknown) {
    setEnvoi(true)
    setErreur('')
    try {
      props.onEnregistre(await api<ObjectifsPdv>(chemin, { method, body }))
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  function enregistrer(e: FormEvent) {
    e.preventDefault()
    const valeurs = Object.fromEntries(CHAMPS_AJUSTEMENT.map((c) => [c.cle, saisie[c.cle].trim() === '' ? null : Number(saisie[c.cle])]))
    if (Object.values(valeurs).every((x) => x == null)) {
      setErreur('Saisissez au moins un objectif. Un champ laissé vide garde l’objectif calculé.')
      return
    }
    void envoyer('PUT', { ...valeurs, motif: motif.trim() })
  }

  return (
    <Modale titre={`Ajuster l’objectif de ${pdv.nom ?? pdv.numdist}`} onFermer={() => (envoi ? undefined : props.onFermer())}>
      <form onSubmit={enregistrer}>
        <p className="muet">
          Objectif de {nomMois(props.mois)} pour ce point de vente (n° {pdv.numdist}). Laissez vide pour garder
          l’objectif calculé. L’objectif global du mois ne change pas.
        </p>
        <div className="grille-objectifs">
          {CHAMPS_AJUSTEMENT.map((c, i) => {
            const x = pdv[c.volet]
            const calcule = x[`calcule_${c.sorte}`]
            return (
              <label className="champ" key={c.cle}>
                {c.libelle}
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={10000000}
                  step={1}
                  autoFocus={i === 0}
                  value={saisie[c.cle]}
                  placeholder={calcule == null ? 'pas d’objectif' : `calculé : ${formatNombre.format(calcule)}`}
                  onChange={(e) => setSaisie({ ...saisie, [c.cle]: e.target.value })}
                />
                <span className="aide">
                  {props.reference} : {formatNombre.format(x[`reference_${c.sorte}`])} · ce mois-ci : {formatNombre.format(x[`realise_${c.sorte}`])}
                </span>
              </label>
            )
          })}
        </div>
        <label className="champ">
          Motif de l’ajustement
          <input type="text" required minLength={3} maxLength={300} value={motif} placeholder="Exemple : mois de novembre creux, fermeture de deux semaines" onChange={(e) => setMotif(e.target.value)} />
        </label>
        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <div className="modale-actions">
          {pdv.ajustement && (
            <button type="button" className="bouton discret" disabled={envoi} onClick={() => void envoyer('DELETE')}>
              Revenir au calcul
            </button>
          )}
          <button type="button" className="bouton discret" disabled={envoi} onClick={props.onFermer}>
            Annuler
          </button>
          <button type="submit" className="bouton" disabled={envoi}>
            {envoi ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </form>
    </Modale>
  )
}

function FormulaireObjectifs(props: { mois: string; objectifs: ChiffresMensuels; onFermer: () => void; onEnregistre: (s: Suivi) => void }) {
  const [saisie, setSaisie] = useState<Record<CleMensuel, string>>(
    () => Object.fromEntries(COLONNES_MENSUEL.map((c) => [c.cle, props.objectifs[c.cle]?.toString() ?? ''])) as Record<CleMensuel, string>,
  )
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  async function reprendre() {
    setErreur('')
    try {
      const precedent = await api<Suivi>(`/api/suivi-mensuel/${decaler(props.mois, -1)}`)
      if (!precedent.objectifs_definis) {
        setErreur(`Aucun objectif n’a été défini pour ${nomMois(decaler(props.mois, -1))}.`)
        return
      }
      setSaisie(Object.fromEntries(COLONNES_MENSUEL.map((c) => [c.cle, precedent.objectifs[c.cle]?.toString() ?? ''])) as Record<CleMensuel, string>)
    } catch (e) {
      setErreur(messageErreur(e))
    }
  }

  async function enregistrer(e: FormEvent) {
    e.preventDefault()
    setEnvoi(true)
    setErreur('')
    const corps = Object.fromEntries(
      COLONNES_MENSUEL.map((c) => [c.cle, SANS_OBJECTIF.includes(c.cle) || saisie[c.cle].trim() === '' ? null : Number(saisie[c.cle])]),
    )
    try {
      props.onEnregistre(await api<Suivi>(`/api/suivi-mensuel/${props.mois}/objectifs`, { method: 'PUT', body: corps }))
    } catch (err) {
      setErreur(messageErreur(err))
      setEnvoi(false)
    }
  }

  return (
    <Modale titre={`Objectifs de ${nomMois(props.mois)}`} onFermer={() => (envoi ? undefined : props.onFermer())}>
      <form onSubmit={enregistrer}>
        <p className="muet">
          Saisissez le nombre à atteindre sur le mois entier. Laissez vide une colonne qui n’a pas d’objectif. Les
          échanges de décodeur et les réabonnements VAD sont seulement affichés dans le tableau : ils n’ont pas
          d’objectif.
        </p>
        <div className="grille-objectifs">
          {COLONNES_MENSUEL.filter((c) => !SANS_OBJECTIF.includes(c.cle)).map((c, i) => (
            <label className="champ" key={c.cle}>
              {c.libelle}
              <input
                type="number"
                inputMode="numeric"
                min={0}
                max={10000000}
                step={1}
                value={saisie[c.cle]}
                autoFocus={i === 0}
                placeholder="pas d’objectif"
                onChange={(e) => setSaisie({ ...saisie, [c.cle]: e.target.value })}
              />
              <span className="aide">{c.aide}</span>
            </label>
          ))}
        </div>
        {erreur && (
          <p className="alerte" role="alert">
            {erreur}
          </p>
        )}
        <div className="modale-actions">
          <button type="button" className="bouton discret" disabled={envoi} onClick={reprendre}>
            Reprendre ceux du mois dernier
          </button>
          <button type="button" className="bouton discret" disabled={envoi} onClick={props.onFermer}>
            Annuler
          </button>
          <button className="bouton principal" disabled={envoi}>
            {envoi ? 'Enregistrement…' : 'Enregistrer les objectifs'}
          </button>
        </div>
      </form>
    </Modale>
  )
}
