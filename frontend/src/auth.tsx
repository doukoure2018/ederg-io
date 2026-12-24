import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiError, api, definirJeton, ecouterSessionPerdue, rafraichir, type Session, type Utilisateur } from './api'

/** Ce que l'appareil retient pour proposer le code PIN : jamais le PIN lui-même. */
export interface AppareilPin {
  appareil: string
  identifiant: string
  nom: string
}

interface Auth {
  utilisateur: Utilisateur | null
  /** Vrai tant qu'on ne sait pas encore si une session existe. */
  chargement: boolean
  /** Le code PIN enregistré sur cet appareil, s'il y en a un. */
  pin: AppareilPin | null
  /** Vrai juste après une connexion par mot de passe, pour proposer de créer un PIN. */
  pinPropose: boolean
  connecter: (identifiant: string, motDePasse: string) => Promise<void>
  connecterPin: (pin: string) => Promise<void>
  /** Sans mot de passe fourni, celui de la connexion qui vient d'avoir lieu est utilisé. */
  creerPin: (pin: string, motDePasse?: string) => Promise<void>
  passerPin: () => void
  oublierPin: () => Promise<void>
  changerMotDePasse: (ancien: string, nouveau: string) => Promise<void>
  deconnecter: () => Promise<void>
}

const CLE_PIN = 'ederg-pin'
const CLE_REFUS = 'ederg-pin-refus'

function lirePin(): AppareilPin | null {
  try {
    const lu = JSON.parse(localStorage.getItem(CLE_PIN) ?? 'null')
    return lu && typeof lu.appareil === 'string' ? lu : null
  } catch {
    return null
  }
}

const Contexte = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null>(null)
  const [chargement, setChargement] = useState(true)
  const [pin, setPin] = useState<AppareilPin | null>(lirePin)
  // Mot de passe de la connexion en cours, gardé en mémoire le temps de proposer le PIN.
  const [motDePasseRecent, setMotDePasseRecent] = useState<string | null>(null)

  const appliquer = useCallback((session: Session | null) => {
    definirJeton(session?.jeton_acces ?? null)
    setUtilisateur(session?.utilisateur ?? null)
    if (!session) setMotDePasseRecent(null)
  }, [])

  const retenirPin = useCallback((valeur: AppareilPin | null) => {
    try {
      if (valeur) localStorage.setItem(CLE_PIN, JSON.stringify(valeur))
      else localStorage.removeItem(CLE_PIN)
    } catch {
      // Stockage indisponible (navigation privée) : le PIN ne survivra pas à la fermeture.
    }
    setPin(valeur)
  }, [])

  useEffect(() => {
    ecouterSessionPerdue(() => appliquer(null))
    // Au chargement de la page : reprendre la session si le cookie est encore valable.
    rafraichir()
      .then(appliquer)
      .catch(() => appliquer(null))
      .finally(() => setChargement(false))
  }, [appliquer])

  const valeur = useMemo<Auth>(() => {
    const refuse = () => {
      try {
        return localStorage.getItem(CLE_REFUS) === '1'
      } catch {
        return false
      }
    }
    return {
      utilisateur,
      chargement,
      pin,
      pinPropose: motDePasseRecent !== null && utilisateur !== null && !utilisateur.doit_changer_mot_de_passe,
      connecter: async (identifiant, motDePasse) => {
        const session = await api<Session>('/api/auth/connexion', {
          method: 'POST',
          body: { identifiant, mot_de_passe: motDePasse },
        })
        // Un autre compte se connecte sur cet appareil : le PIN du précédent n'a plus lieu d'être.
        const autre = pin !== null && pin.identifiant !== session.utilisateur.identifiant
        if (autre) {
          api('/api/auth/pin/oublier', { method: 'POST', body: { appareil: pin.appareil } }).catch(() => {})
          retenirPin(null)
        }
        appliquer(session)
        if ((pin === null || autre) && !refuse()) setMotDePasseRecent(motDePasse)
      },
      connecterPin: async (code) => {
        if (!pin) return
        try {
          appliquer(await api<Session>('/api/auth/connexion-pin', { method: 'POST', body: { appareil: pin.appareil, pin: code } }))
        } catch (e) {
          // Code supprimé côté serveur (trop d'essais, mot de passe changé…) : l'appareil l'oublie aussi.
          if (e instanceof ApiError && (e.code === 'PIN_BLOQUE' || e.code === 'PIN_INDISPONIBLE')) retenirPin(null)
          throw e
        }
      },
      creerPin: async (code, motDePasse) => {
        if (!utilisateur) return
        const cree = await api<{ appareil: string }>('/api/auth/pin', {
          method: 'POST',
          body: { pin: code, mot_de_passe: motDePasse ?? motDePasseRecent ?? '', appareil: pin?.appareil ?? null },
        })
        retenirPin({ appareil: cree.appareil, identifiant: utilisateur.identifiant, nom: utilisateur.nom })
        setMotDePasseRecent(null)
        try {
          localStorage.removeItem(CLE_REFUS)
        } catch {
          // sans importance
        }
      },
      passerPin: () => {
        try {
          localStorage.setItem(CLE_REFUS, '1')
        } catch {
          // sans importance
        }
        setMotDePasseRecent(null)
      },
      oublierPin: async () => {
        if (pin) await api('/api/auth/pin/oublier', { method: 'POST', body: { appareil: pin.appareil } }).catch(() => {})
        retenirPin(null)
      },
      changerMotDePasse: async (ancien, nouveau) => {
        const session = await api<Session>('/api/auth/changer-mot-de-passe', { method: 'POST', body: { ancien, nouveau } })
        // Le serveur a effacé les PIN du compte : on propose d'en recréer un avec le nouveau mot de passe.
        const avait = pin !== null
        retenirPin(null)
        appliquer(session)
        if (avait || !refuse()) setMotDePasseRecent(nouveau)
      },
      deconnecter: async () => {
        await api('/api/auth/deconnexion', { method: 'POST' }).catch(() => {})
        appliquer(null)
      },
    }
  }, [utilisateur, chargement, pin, motDePasseRecent, appliquer, retenirPin])

  return <Contexte.Provider value={valeur}>{children}</Contexte.Provider>
}

export function useAuth(): Auth {
  const auth = useContext(Contexte)
  if (!auth) throw new Error('useAuth doit être utilisé sous AuthProvider')
  return auth
}

/** Vrai pour la logistique et l'administrateur : ceux qui modifient le stock, les entrepôts et traitent les écarts. */
export function useGere(): boolean {
  const { utilisateur } = useAuth()
  return !!utilisateur && (utilisateur.role === 'ADMIN' || utilisateur.role === 'LOGISTIQUE')
}
