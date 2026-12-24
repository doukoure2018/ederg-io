import { useCallback, useEffect, useState, type FormEvent } from 'react'
import Lien from '../components/Lien'
import { api, COLONNES_MENSUEL, SANS_OBJECTIF, droits, formatDate, formatNombre, messageErreur, type ChiffresMensuels, type CleMensuel, type ObjectifsPdv, type SuiviMensuel as Suivi } from '../api'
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

/** Le tableau du mois : une ligne par jour, comparé aux objectifs saisis par le responsable commercial. */
export default function SuiviMensuel() {
  const [mois, setMois] = useState(CE_MOIS())
  const [suivi, setSuivi] = useState<Suivi | null>(null)
  const [erreur, setErreur] = useState('')
  const [edition, setEdition] = useState(false)
  const [message, setMessage] = useState('')
  const [parPdv, setParPdv] = useState<ObjectifsPdv | null>(null)
  const { utilisateur } = useAuth()
  // Seul le responsable commercial (ou l'administrateur) saisit les objectifs ; les autres les lisent.
  const saisit = !!utilisateur && droits(utilisateur.role).objectifs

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
  // Jours qui restent dans le mois en cours, aujourd'hui compris : sert au rythme à tenir.
  const joursRestants = enCours ? new Date(new Date().getFullYear(), new Date().getMonth() + 1, 0).getDate() - new Date().getDate() + 1 : 0
  const manquants = suivi ? suivi.jours.filter((j) => j.chiffres === null).length : 0

  return (
    <>
      <div className="titre-page">
        <h1>Suivi mensuel</h1>
        <div className="actions-titre">
          <BoutonExport chemin={`/api/exports/suivi-mensuel?mois=${mois}`} />
          {saisit && (
            <button className="bouton principal" onClick={() => setEdition(true)} disabled={!suivi}>
              {suivi?.objectifs_definis ? 'Modifier les objectifs' : 'Définir les objectifs'}
            </button>
          )}
        </div>
      </div>
      <p className="muet">
        Les chiffres de chaque jour viennent des rapports Canal+ importés (journaliers, hebdomadaires ou mensuels) ; les
        objectifs du mois sont saisis ici par le responsable commercial, en début de mois.
      </p>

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
                  </section>
                )
              })}
            </div>
          )}

          <p className="muet petit-texte">
            {suivi.jours_importes} jour(s) couverts par un rapport importé
            {manquants > 0 ? `, ${manquants} sans rapport (non comptés)` : ''}. Colonne VAD :{' '}
            {suivi.points_de_vente_vad.length > 0
              ? suivi.points_de_vente_vad.join(', ')
              : 'aucun point de vente n’est marqué VAD (à cocher dans la fiche du point de vente)'}
            .
            {suivi.objectifs_definis && suivi.objectifs_par && suivi.objectifs_le
              ? ` Objectifs saisis par ${suivi.objectifs_par} le ${formatDate.format(new Date(suivi.objectifs_le))}.`
              : ''}
          </p>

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
                {suivi.jours.map((j) =>
                  j.chiffres ? (
                    <tr key={j.jour}>
                      <td data-libelle="Jour">
                        <Lien to={`/rapports/${j.import_id}`}>{jourDe(j.jour)}</Lien>
                      </td>
                      {COLONNES_MENSUEL.map((c) => (
                        <td key={c.cle} data-libelle={c.court} className="nombre">
                          {j.chiffres![c.cle] === 0 ? <span className="muet">0</span> : valeur(j.chiffres![c.cle])}
                        </td>
                      ))}
                    </tr>
                  ) : (
                    <tr key={j.jour} className="jour-sans-rapport">
                      <td data-libelle="Jour">{jourDe(j.jour)}</td>
                      <td colSpan={COLONNES_MENSUEL.length} className="muet">
                        Rapport non importé
                      </td>
                    </tr>
                  ),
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

          {parPdv && <ObjectifsParPdv donnees={parPdv} mois={mois} saisit={saisit} />}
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

const pct = (realise: number, objectif: number | null) => (objectif ? `${Math.round((100 * realise) / objectif)}\u00a0%` : '')

/**
 * L'objectif de chaque point de vente, selon la règle du classeur « calcul objectif » :
 * sa part dans le réalisé du mois précédent, appliquée à l'objectif global du mois.
 */
function ObjectifsParPdv({ donnees, mois, saisit }: { donnees: ObjectifsPdv; mois: string; saisit: boolean }) {
  const [recherche, setRecherche] = useState('')
  const reference = nomMois(donnees.mois_reference.slice(0, 7))
  const incomplet = donnees.reference_jours_importes < donnees.reference_jours
  const sansObjectif = donnees.objectif_recrut == null && donnees.objectif_reabo == null
  const cherche = recherche.trim().toLowerCase()
  const lignes = donnees.points_de_vente.filter(
    (p) => !cherche || (p.nom ?? '').toLowerCase().includes(cherche) || p.numdist.includes(cherche) || (p.localite ?? '').toLowerCase().includes(cherche),
  )

  return (
    <section className="objectifs-pdv">
      <div className="section-titre">
        <h2>Objectifs par point de vente</h2>
        <BoutonExport chemin={`/api/exports/objectifs-pdv?mois=${mois}`} />
      </div>
      <p className="muet">
        Objectif d’un point de vente = sa part dans le réalisé de {reference} × l’objectif global de {nomMois(mois)}.
        Recrutements et réabonnements sont répartis séparément, satellite et TNT ensemble.
      </p>
      <dl className="chiffres">
        <div>
          <dt>Recrutements réalisés en {reference}</dt>
          <dd>{formatNombre.format(donnees.total_reference_recrut)}</dd>
          <small className="muet">tout le réseau</small>
        </div>
        <div>
          <dt>Objectif recrutements de {nomMois(mois)}</dt>
          <dd>{donnees.objectif_recrut == null ? '—' : formatNombre.format(donnees.objectif_recrut)}</dd>
          <small className="muet">satellite + TNT</small>
        </div>
        <div>
          <dt>Réabonnements réalisés en {reference}</dt>
          <dd>{formatNombre.format(donnees.total_reference_reabo)}</dd>
          <small className="muet">tout le réseau</small>
        </div>
        <div>
          <dt>Objectif réabonnements de {nomMois(mois)}</dt>
          <dd>{donnees.objectif_reabo == null ? '—' : formatNombre.format(donnees.objectif_reabo)}</dd>
          <small className="muet">satellite + TNT</small>
        </div>
      </dl>
      {donnees.reference_jours_importes === 0 ? (
        <p className="alerte" role="alert">
          Aucun rapport de {reference} n’est importé : les objectifs par point de vente ne peuvent pas être calculés.
          Importez les rapports de {reference} (journaliers, hebdomadaires ou le rapport du mois) dans « Rapports
          Canal+ ».
        </p>
      ) : (
        incomplet && (
          <p className="alerte ambre" role="status">
            Le mois de {reference} n’est couvert que {donnees.reference_jours_importes} jour(s) sur{' '}
            {donnees.reference_jours} par les rapports importés : la répartition entre points de vente est calculée sur une base incomplète. Importez
            les rapports manquants pour qu’elle soit juste.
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
      <div className="filtres">
        <input
          type="search"
          aria-label="Chercher un point de vente"
          placeholder="Chercher un point de vente…"
          value={recherche}
          onChange={(e) => setRecherche(e.target.value)}
        />
      </div>
      {lignes.length === 0 ? (
        <p className="vide">Aucun point de vente ne correspond.</p>
      ) : (
        <Pagine lignes={lignes}>
          {(lignesPage) => (
            <div className="tableau-defilant">
              <table className="tableau">
                <thead>
                  <tr>
                    <th>Point de vente</th>
                    <th className="nombre">Recrut. {reference}</th>
                    <th className="nombre">Objectif recrut.</th>
                    <th className="nombre">Réalisé</th>
                    <th className="nombre">%</th>
                    <th className="nombre">Réabo. {reference}</th>
                    <th className="nombre">Objectif réabo.</th>
                    <th className="nombre">Réalisé</th>
                    <th className="nombre">%</th>
                  </tr>
                </thead>
                <tbody>
                  {lignesPage.map((p) => (
                    <tr key={p.numdist}>
                      <td data-libelle="Nom">
                        {p.pdv_id ? <Lien to={`/points-de-vente/${p.pdv_id}`}>{p.nom}</Lien> : <strong>{p.nom ?? p.numdist}</strong>}
                        <div className="muet petit-texte">
                          N° {p.numdist}
                          {p.localite ? ` · ${p.localite}` : ''}
                          {p.pdv_id ? '' : ' · absent de la liste'}
                        </div>
                      </td>
                      <td data-libelle={`Recrutements ${reference}`} className="nombre">
                        {formatNombre.format(p.reference_recrut)}
                      </td>
                      <td data-libelle="Objectif recrutements" className="nombre">
                        <strong>{valeur(p.objectif_recrut) || '—'}</strong>
                      </td>
                      <td data-libelle="Recrutements réalisés" className="nombre">
                        {formatNombre.format(p.realise_recrut)}
                      </td>
                      <td data-libelle="% recrutements" className="nombre">
                        {pct(p.realise_recrut, p.objectif_recrut)}
                      </td>
                      <td data-libelle={`Réabonnements ${reference}`} className="nombre">
                        {formatNombre.format(p.reference_reabo)}
                      </td>
                      <td data-libelle="Objectif réabonnements" className="nombre">
                        <strong>{valeur(p.objectif_reabo) || '—'}</strong>
                      </td>
                      <td data-libelle="Réabonnements réalisés" className="nombre">
                        {formatNombre.format(p.realise_reabo)}
                      </td>
                      <td data-libelle="% réabonnements" className="nombre">
                        {pct(p.realise_reabo, p.objectif_reabo)}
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
