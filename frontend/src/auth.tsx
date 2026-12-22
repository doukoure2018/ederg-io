import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, definirJeton, ecouterSessionPerdue, rafraichir, type Session, type Utilisateur } from './api'

interface Auth {
  utilisateur: Utilisateur | null
  /** Vrai tant qu'on ne sait pas encore si une session existe. */
  chargement: boolean
  connecter: (identifiant: string, motDePasse: string) => Promise<void>
  changerMotDePasse: (ancien: string, nouveau: string) => Promise<void>
  deconnecter: () => Promise<void>
}

const Contexte = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null>(null)
  const [chargement, setChargement] = useState(true)

  const appliquer = useCallback((session: Session | null) => {
    definirJeton(session?.jeton_acces ?? null)
    setUtilisateur(session?.utilisateur ?? null)
  }, [])

  useEffect(() => {
    ecouterSessionPerdue(() => appliquer(null))
    // Au chargement de la page : reprendre la session si le cookie est encore valable.
    rafraichir()
      .then(appliquer)
      .catch(() => appliquer(null))
      .finally(() => setChargement(false))
  }, [appliquer])

  const valeur = useMemo<Auth>(
    () => ({
      utilisateur,
      chargement,
      connecter: async (identifiant, motDePasse) => {
        appliquer(
          await api<Session>('/api/auth/connexion', {
            method: 'POST',
            body: { identifiant, mot_de_passe: motDePasse },
          }),
        )
      },
      changerMotDePasse: async (ancien, nouveau) => {
        appliquer(
          await api<Session>('/api/auth/changer-mot-de-passe', { method: 'POST', body: { ancien, nouveau } }),
        )
      },
      deconnecter: async () => {
        await api('/api/auth/deconnexion', { method: 'POST' }).catch(() => {})
        appliquer(null)
      },
    }),
    [utilisateur, chargement, appliquer],
  )

  return <Contexte.Provider value={valeur}>{children}</Contexte.Provider>
}

export function useAuth(): Auth {
  const auth = useContext(Contexte)
  if (!auth) throw new Error('useAuth doit être utilisé sous AuthProvider')
  return auth
}
