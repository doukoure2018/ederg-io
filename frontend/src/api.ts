export type Role = 'ADMIN' | 'LOGISTIQUE' | 'COMMERCIAL' | 'SUIVI_ENTREPOT'

export const LIBELLE_ROLE: Record<Role, string> = {
  ADMIN: 'Administrateur',
  LOGISTIQUE: 'Responsable logistique',
  COMMERCIAL: 'Responsable commercial',
  SUIVI_ENTREPOT: 'Suivi entrepôt',
}

/** Ce que chaque profil peut faire. Le serveur applique les mêmes règles : ceci ne sert qu'à l'affichage. */
export function droits(role: Role) {
  const admin = role === 'ADMIN'
  const logistique = admin || role === 'LOGISTIQUE'
  return {
    /** Entrepôts (ajout, modification), décodeurs transférés, seuils, traitement des écarts, annulation d'un rapport. */
    stock: logistique,
    /** Commandes d'approvisionnement : tout le monde sauf le commercial. */
    commandes: role !== 'COMMERCIAL',
    /** Créer et valider une commande. */
    validerCommandes: logistique,
    /** Points de vente et rapports Canal+. */
    reseau: logistique || role === 'COMMERCIAL',
    /** Saisie des objectifs du mois. */
    objectifs: admin || role === 'COMMERCIAL',
    utilisateurs: admin,
  }
}

/** Vrai si ce profil peut ouvrir cette page : sert à ne pas afficher un lien qui ne mène nulle part. */
export function accessible(role: Role, chemin: string): boolean {
  const d = droits(role)
  switch ('/' + (chemin.split(/[/?#]/)[1] ?? '')) {
    case '/commandes':
      return d.commandes
    case '/points-de-vente':
    case '/rapports':
      return d.reseau
    case '/decodeurs':
      return d.stock
    case '/utilisateurs':
      return d.utilisateurs
    default:
      return true
  }
}

export interface Utilisateur {
  id: number
  identifiant: string
  nom: string
  telephone: string | null
  role: Role
  /** Entrepôt de rattachement d'un compte « suivi entrepôt » ; null = tous les entrepôts. */
  entrepot_id: number | null
  actif: boolean
  doit_changer_mot_de_passe: boolean
  derniere_connexion: string | null
  cree_le: string
}

export interface Session {
  jeton_acces: string
  utilisateur: Utilisateur
}

export interface UtilisateurAvecMotDePasse {
  utilisateur: Utilisateur
  mot_de_passe_temporaire: string
}

/** Les trois types de décodeur suivis en stock. Un « nu » est un décodeur seul, sorti lors d'un échange. */
export type TypeDecodeur = 'SAT' | 'TNT' | 'NU'
export const TYPES_DECODEUR: { cle: TypeDecodeur; libelle: string; pluriel: string }[] = [
  { cle: 'SAT', libelle: 'Satellite', pluriel: 'satellite' },
  { cle: 'TNT', libelle: 'TNT', pluriel: 'TNT' },
  { cle: 'NU', libelle: 'Nu', pluriel: 'nus' },
]
export const LIBELLE_TYPE: Record<TypeDecodeur, string> = { SAT: 'Satellite', TNT: 'TNT', NU: 'Nu' }

export interface Entrepot {
  id: number
  nom: string
  localite: string | null
  actif: boolean
  en_stock: number
  reserves: number
  /** Le même stock, type par type. */
  par_type: Record<TypeDecodeur, { en_stock: number; reserves: number }>
}

export interface PointDeVente {
  id: number
  numero: string | null
  nom: string
  localite: string | null
  actif: boolean
  /** Point de vente VAD : ses recrutements ont leur colonne dans le suivi mensuel. */
  vad: boolean
  /** Tout ce que le point de vente détient : décodeurs numérotés + reste du stock de départ. */
  stock: number
  /** Dans `stock`, les décodeurs TNT et nus ; le reste est du satellite. */
  stock_tnt: number
  stock_nu: number
  vendus: number
  sans_numero: number
  stock_depart: number
  stock_depart_le: string | null
}

export type EtatDecodeur = 'RESERVE' | 'CHEZ_PDV' | 'VENDU' | 'RETIRE'

export const LIBELLE_ETAT: Record<EtatDecodeur, string> = {
  RESERVE: 'Réservé',
  CHEZ_PDV: 'Chez un point de vente',
  VENDU: 'Vendu',
  RETIRE: 'Retiré',
}

export interface Decodeur {
  id: number
  numero: string
  numero_carte: string | null
  type: TypeDecodeur
  etat: EtatDecodeur
  entrepot: { id: number; nom: string } | null
  pdv: { id: number; nom: string } | null
  cree_le: string
  modifie_le: string
  commande_id: number | null
  transfere_le: string | null
  parametre_le: string | null
}

export interface Mouvement {
  id: number
  cree_le: string
  type: string
  entrepot: string | null
  pdv: string | null
  acteur: string | null
  commentaire: string | null
}

export interface MouvementEntrepot {
  id: number
  cree_le: string
  type: 'ENTREE' | 'RETRAIT' | 'SORTIE'
  type_decodeur: TypeDecodeur
  quantite: number
  commande_id: number | null
  acteur: string | null
  commentaire: string | null
}

export interface PdvLigne {
  numero: string | null
  nom: string
  localite: string | null
}

export interface PdvImportBilan {
  simulation: boolean
  lignes_lues: number
  nouveaux: PdvLigne[]
  modifies: { numero: string; avant: PdvLigne; apres: PdvLigne }[]
  inchanges: number
  anomalies: { ligne: number; numero: string | null; nom: string | null; motif: string }[]
}

export interface ImportRapport {
  id: number
  date_debut: string
  date_fin: string
  distributeur: string | null
  nom_fichier: string | null
  nb_lignes: number
  nb_recrutements: number
  nb_rapproches: number
  nb_sur_stock_depart: number
  nb_avant_stock_depart: number
  reabonnements: Reabonnements
  /** Toutes les opérations par code mouvement : { MODART: { satellite, tnt }, … } */
  operations: Record<string, { satellite: number; tnt: number }>
  /** Part des points de vente VAD dans ce rapport. */
  vad: { recrut_sat?: number; recrut_tnt?: number; reabo?: number }
  nb_recrutements_tnt: number
  nb_ecarts: number
  mouvements: Record<string, number> | null
  /** Rapport d'avant le suivi du stock : compté dans les statistiques, sans effet sur le stock. */
  historique: boolean
  statut: 'ACTIF' | 'REMPLACE' | 'ANNULE'
  importe_par: string | null
  importe_le: string
}

export interface ImportBilan {
  simulation: boolean
  import_id: number | null
  date_debut: string
  date_fin: string
  distributeur: string | null
  lignes: number
  mouvements: Record<string, number>
  recrutements: number
  rapproches: number
  sur_stock_depart: number
  avant_stock_depart: number
  reabonnements: Reabonnements
  /** Toutes les opérations par code mouvement : { MODART: { satellite, tnt }, … } */
  operations: Record<string, { satellite: number; tnt: number }>
  /** Part des points de vente VAD dans ce rapport. */
  vad: { recrut_sat?: number; recrut_tnt?: number; reabo?: number }
  recrutements_tnt: number
  ecarts: Record<string, number>
  pdvs_inconnus: { numero: string; nom: string | null; lignes: number; recrutements: number }[]
  remplace: { id: number; nom_fichier: string | null; importe_le: string; importe_par: string | null; identique: boolean } | null
  remplacement_autorise: boolean
  /** Jours du fichier déjà couverts par un autre rapport : leurs lignes ne sont pas importées. */
  jours_ecartes: string[]
  lignes_ecartees: number
  /** Toute la période est antérieure au suivi du stock : l'import en historique est proposé. */
  anterieur_au_suivi: boolean
  historique: boolean
}

export interface Recrutement {
  id: number
  import_id: number
  date_rapport: string
  numdist: string
  nomdist: string | null
  pdv: { id: number; nom: string } | null
  numabo: string
  numcarte: string
  article: string | null
  date_vente: string | null
  decodeur_id: number | null
  detenteur: string | null
  ecart: string | null
  sur_stock_depart: boolean
  avant_stock_depart: boolean
  tnt: boolean
  echange: boolean
  traite_le: string | null
  traite_par: string | null
  note: string | null
}

export const LIBELLE_ECART: Record<string, string> = {
  CARTE_INCONNUE: 'Décodeur jamais enregistré',
  PDV_DIFFERENT: 'Vendu par un autre point de vente',
  PDV_INCONNU: 'Point de vente absent de la liste',
  ENCORE_EN_ENTREPOT: 'Vendu mais encore en entrepôt',
  DEJA_VENDU: 'Déjà vendu auparavant',
  RETIRE: 'Vendu mais retiré du stock',
}

/** Ce que chaque écart veut dire, et ce qu'il faut faire. Affiché partout où un écart est nommé. */
export const EXPLICATION_ECART: Record<string, string> = {
  CARTE_INCONNUE:
    'Canal+ déclare la vente d’un décodeur dont le numéro n’a jamais été scanné dans une commande, et le point de vente n’a plus de stock de départ pour la couvrir. À vérifier : d’où vient ce décodeur ?',
  PDV_DIFFERENT:
    'Le décodeur a été remis à un point de vente, mais c’est un autre qui l’a vendu. Il a peut-être été prêté ou revendu entre points de vente.',
  PDV_INCONNU:
    'La vente vient d’un point de vente qui n’existe pas dans votre liste. Créez-le, puis réimportez le rapport.',
  ENCORE_EN_ENTREPOT:
    'Le décodeur est vendu alors que sa commande n’est pas encore validée : pour le système, il est toujours en entrepôt. Validez la commande, puis réimportez le rapport.',
  DEJA_VENDU: 'Ce décodeur figurait déjà comme vendu dans un rapport précédent. Il apparaît deux fois chez Canal+.',
  RETIRE: 'Le décodeur avait été retiré du stock (cassé, perdu, rendu) et il est pourtant vendu.',
}

export const LIBELLE_MOUVEMENT_CANAL: Record<string, string> = {
  CREAT: 'Recrutements',
  REAAP: 'Réabonnements à échéance',
  REAAV: 'Réabonnements d’avance',
  MODART: 'Modifications',
  PREST: 'Prestations',
  PAYECH: 'Échanges',
}

/** L'ordre d'affichage des opérations ; un code inconnu vient à la suite. */
export const ORDRE_MOUVEMENT_CANAL = ['CREAT', 'REAAP', 'REAAV', 'MODART', 'PREST', 'PAYECH']

/** « 2026-12-21 » → « 21/12/2026 », sans décalage de fuseau. */
export function jour(iso: string): string {
  const [a, m, j] = iso.split('-')
  return `${j}/${m}/${a}`
}

export function periode(r: { date_debut: string; date_fin: string }): string {
  return r.date_debut === r.date_fin ? jour(r.date_debut) : `${jour(r.date_debut)} au ${jour(r.date_fin)}`
}

export type StatutCommande = 'A_PREPARER' | 'PREPAREE' | 'VALIDEE' | 'REJETEE' | 'ANNULEE'

export const LIBELLE_STATUT_COMMANDE: Record<StatutCommande, string> = {
  A_PREPARER: 'À préparer',
  PREPAREE: 'À valider',
  VALIDEE: 'Validée',
  REJETEE: 'Rejetée',
  ANNULEE: 'Annulée',
}

export const COULEUR_STATUT_COMMANDE: Record<StatutCommande, string> = {
  A_PREPARER: 'ambre',
  PREPAREE: 'ambre',
  VALIDEE: 'vert',
  REJETEE: 'rouge',
  ANNULEE: 'gris',
}

export interface Commande {
  id: number
  statut: StatutCommande
  quantite: number
  scannes: number
  par_type: Record<TypeDecodeur, { demandes: number; scannes: number }>
  pdv: { id: number; numero: string | null; nom: string; localite: string | null }
  entrepot: { id: number; nom: string }
  commentaire: string | null
  motif: string | null
  cree_par: string | null
  cree_le: string
  prepare_par: string | null
  prepare_le: string | null
  cloture_par: string | null
  cloture_le: string | null
  decodeurs: { id: number; numero: string; numero_carte: string | null; type: TypeDecodeur; scanne_le: string; scanne_par: string | null }[] | null
}

export const formatDate = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
export const formatNombre = new Intl.NumberFormat('fr-FR')

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message)
  }
}

// Le jeton d'accès ne vit qu'en mémoire : il disparaît à la fermeture de l'onglet.
// La session longue est portée par un cookie que JavaScript ne peut pas lire.
let jeton: string | null = null
let surSessionPerdue: () => void = () => {}

export function definirJeton(valeur: string | null) {
  jeton = valeur
}

export function ecouterSessionPerdue(f: () => void) {
  surSessionPerdue = f
}

let rafraichissement: Promise<Session | null> | null = null

/** Échange le cookie de session contre un nouveau jeton d'accès. Un seul appel à la fois, onglets compris. */
export function rafraichir(): Promise<Session | null> {
  if (!rafraichissement) {
    const appel = async (): Promise<Session | null> => {
      const r = await fetch('/api/auth/rafraichir', { method: 'POST', credentials: 'same-origin' })
      if (!r.ok) return null
      const session: Session = await r.json()
      jeton = session.jeton_acces
      return session
    }
    rafraichissement = (
      navigator.locks ? navigator.locks.request('ederg-rafraichir', appel) : appel()
    ).finally(() => {
      rafraichissement = null
    })
  }
  return rafraichissement
}

export async function api<T>(chemin: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const fichier = options.body instanceof FormData
  const envoyer = () =>
    fetch(chemin, {
      method: options.method ?? 'GET',
      credentials: 'same-origin',
      headers: {
        // Pour un envoi de fichier (FormData), le navigateur fixe lui-même le type et sa frontière.
        ...(options.body !== undefined && !fichier ? { 'Content-Type': 'application/json' } : {}),
        ...(jeton ? { Authorization: `Bearer ${jeton}` } : {}),
      },
      body: fichier ? (options.body as FormData) : options.body !== undefined ? JSON.stringify(options.body) : undefined,
    })

  let reponse: Response
  try {
    reponse = await envoyer()
    if (reponse.status === 401 && !chemin.startsWith('/api/auth/connexion')) {
      // Jeton d'accès expiré : on le renouvelle une fois, sans déranger l'utilisateur.
      if (await rafraichir()) reponse = await envoyer()
      else surSessionPerdue()
    }
  } catch {
    throw new ApiError(0, 'RESEAU', 'Connexion au serveur impossible. Vérifiez votre réseau puis réessayez.')
  }

  if (reponse.status === 204) return undefined as T
  const corps = await reponse.json().catch(() => null)
  if (!reponse.ok) {
    const detail = corps?.detail
    throw new ApiError(
      reponse.status,
      detail?.code ?? 'ERREUR',
      typeof detail?.message === 'string' ? detail.message : 'Une erreur est survenue. Réessayez.',
    )
  }
  return corps as T
}

/** Télécharge un export : la requête porte le jeton, ce qu'un simple lien ne peut pas faire. */
export async function telecharger(chemin: string): Promise<void> {
  const envoyer = () =>
    fetch(chemin, { credentials: 'same-origin', headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} })
  let reponse: Response
  try {
    reponse = await envoyer()
    if (reponse.status === 401 && (await rafraichir())) reponse = await envoyer()
  } catch {
    throw new ApiError(0, 'RESEAU', 'Connexion au serveur impossible. Vérifiez votre réseau puis réessayez.')
  }
  if (!reponse.ok) throw new ApiError(reponse.status, 'EXPORT', 'L’export a échoué. Réessayez.')
  const nom = /filename="([^"]+)"/.exec(reponse.headers.get('Content-Disposition') ?? '')?.[1] ?? 'export.xlsx'
  const url = URL.createObjectURL(await reponse.blob())
  const lien = document.createElement('a')
  lien.href = url
  lien.download = nom
  document.body.appendChild(lien)
  lien.click()
  lien.remove()
  URL.revokeObjectURL(url)
}

export interface TableauDeBord {
  jours: number
  seuils: { seuil_pdv: number; seuil_entrepot: number }
  stock: {
    en_entrepot: number
    reserves: number
    chez_pdv: number
    vendus: number
    en_entrepot_par_type: Record<TypeDecodeur, number>
    chez_pdv_par_type: Record<TypeDecodeur, number>
  }
  a_faire: {
    commandes_a_preparer: number
    commandes_a_valider: number
    ecarts_a_traiter: number
    dernier_rapport: string | null
    jours_sans_rapport: number
  }
  pdvs_stock_bas: {
    id: number
    numero: string | null
    nom: string
    localite: string | null
    stock: number
    ventes_periode: number
    commande_en_cours: boolean
  }[]
  entrepots_stock_bas: { id: number; nom: string; en_stock: number; par_type: Record<TypeDecodeur, number>; types_bas: TypeDecodeur[] }[]
  activite: { import_id: number; jour: string; jour_fin: string | null; recrutements: number; recrutements_tnt: number; reabonnements: number; ecarts: number }[]
  meilleurs_pdvs: {
    numdist: string
    nom: string | null
    pdv_id: number | null
    recrutements: number
    reabonnements: number
    montant_ttc: number
  }[]
}

export function messageErreur(e: unknown): string {
  return e instanceof ApiError ? e.message : 'Une erreur est survenue. Réessayez.'
}

export interface StockDepartBilan {
  simulation: boolean
  colonne: string
  date_situation: string
  lignes_lues: number
  retenus: number
  total: number
  modifies: { numero: string; nom: string; avant: number; apres: number }[]
  anomalies: { ligne: number; numero: string | null; nom: string | null; motif: string }[]
}

/** Réabonnements comptés en opérations, satellite et TNT à part. */
export type Reabonnements = Partial<Record<'satellite' | 'tnt', { echeance: number; avance: number; total: number }>>

export interface ActivitePdv {
  numdist: string
  nom: string | null
  pdv_id: number | null
  /** Satellite (groupe KU) et TNT sont comptés séparément, en abonnés. */
  recrutements: number
  recrutements_tnt: number
  reabonnements: number
  reabonnements_tnt: number
  /** MODART, PREST et PAYECH, satellite et TNT confondus, en opérations. */
  modifications: number
  prestations: number
  echanges: number
}

export interface Performances {
  du: string
  au: string
  jours_couverts: string[]
  recrutements: number
  recrutements_tnt: number
  reabonnements: number
  reabonnements_tnt: number
  modifications: number
  prestations: number
  echanges: number
  points_de_vente: (ActivitePdv & { localite: string | null; stock: number | null })[]
  par_jour: (ActivitePdv & { jour: string })[]
}

/** Les sept colonnes du suivi mensuel, dans l'ordre du tableau. */
export const COLONNES_MENSUEL = [
  { cle: 'echanges', court: 'Éch. déc.', libelle: 'Échanges de décodeur', aide: 'PAYECH' },
  { cle: 'recrut_sat', court: 'Recrut. sat', libelle: 'Recrutements satellite', aide: 'CREAT, groupe KU' },
  { cle: 'reabo_sat', court: 'Réabo. sat', libelle: 'Réabonnements satellite', aide: 'REAAP + REAAV, groupe KU' },
  { cle: 'recrut_tnt', court: 'Recrut. TNT', libelle: 'Recrutements TNT', aide: 'CREAT, tableau TNT' },
  { cle: 'reabo_tnt', court: 'Réabo. TNT', libelle: 'Réabonnements TNT', aide: 'REAAP + REAAV, tableau TNT' },
  { cle: 'recrut_vad', court: 'Recrut. VAD', libelle: 'Recrutements VAD', aide: 'CREAT satellite des points de vente VAD' },
  { cle: 'recrut_vad_tnt', court: 'Recrut. VAD TNT', libelle: 'Recrutements VAD en TNT', aide: 'CREAT TNT des points de vente VAD' },
  { cle: 'reabo_vad', court: 'Réabo. VAD', libelle: 'Réabonnements VAD', aide: 'REAAP + REAAV des points de vente VAD' },
] as const

/** Colonnes seulement affichées : on ne leur fixe pas d'objectif. */
export const SANS_OBJECTIF: readonly string[] = ['echanges', 'reabo_vad']

export type CleMensuel = (typeof COLONNES_MENSUEL)[number]['cle']
export type ChiffresMensuels = Record<CleMensuel, number | null>

export interface SuiviMensuel {
  mois: string
  /** `chiffres` vaut null quand aucun rapport n'est importé pour ce jour. */
  jours: { jour: string; chiffres: ChiffresMensuels | null; import_id: number | null }[]
  jours_importes: number
  objectifs: ChiffresMensuels
  objectifs_definis: boolean
  objectifs_par: string | null
  objectifs_le: string | null
  realise: ChiffresMensuels
  reste: ChiffresMensuels
  pourcentage: Partial<Record<CleMensuel, number>>
  points_de_vente_vad: string[]
}

/** Un point de vente, côté satellite ou côté TNT. */
export type CodeSignal = 'TROP_BAS' | 'SANS_OBJECTIF' | 'TROP_HAUT' | 'REFERENCE_INHABITUELLE'

export interface VoletPdv {
  /** Ce que donne la règle ; objectif_* est ce qui est retenu (l'ajustement s'il y en a un). */
  calcule_recrut: number | null
  calcule_reabo: number | null
  ajuste_recrut: boolean
  ajuste_reabo: boolean
  signaux: { code: CodeSignal; mesure: 'recrut' | 'reabo' }[]
  reference_recrut: number
  reference_reabo: number
  objectif_recrut: number | null
  objectif_reabo: number | null
  realise_recrut: number
  realise_reabo: number
}

export interface ObjectifPdv {
  numdist: string
  nom: string | null
  pdv_id: number | null
  localite: string | null
  satellite: VoletPdv
  tnt: VoletPdv
  ajustement: { motif: string; par: string | null; le: string } | null
}

export interface VoletReseau {
  objectif_recrut: number | null
  objectif_reabo: number | null
  /** Ce par quoi le réalisé de chaque point de vente est divisé. */
  diviseur_recrut: number | null
  diviseur_reabo: number | null
  /** Vrai : le diviseur est l'objectif du mois précédent (règle du classeur). Faux : le réalisé du réseau. */
  diviseur_recrut_est_objectif: boolean
  diviseur_reabo_est_objectif: boolean
  total_reference_recrut: number
  total_reference_reabo: number
}

/** Objectifs du mois par point de vente : réalisé du mois précédent ÷ objectif du mois précédent × objectif du mois. */
export interface ObjectifsPdv {
  mois: string
  mois_reference: string
  reference_jours_importes: number
  reference_jours: number
  satellite: VoletReseau
  tnt: VoletReseau
  mois_de_comparaison: string[]
  points_de_vente: ObjectifPdv[]
}
