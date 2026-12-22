import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { LIBELLE_ROLE } from '../api'
import { useAuth } from '../auth'

export default function Layout() {
  const { utilisateur, deconnecter } = useAuth()
  const [ouvert, setOuvert] = useState(false)
  const { pathname } = useLocation()

  // Sur téléphone, le menu se referme dès qu'on change de page.
  useEffect(() => setOuvert(false), [pathname])

  if (!utilisateur) return null
  const gestionnaire = utilisateur.role !== 'SUIVI_ENTREPOT'

  return (
    <div className="coquille">
      <header className={ouvert ? 'barre ouverte' : 'barre'}>
        <div className="barre-tete">
          <NavLink to="/" className="marque">
            <img src="/icone.svg" alt="" width="28" height="28" />
            EDERG Stock
          </NavLink>
          <button
            type="button"
            className="bouton-menu"
            aria-expanded={ouvert}
            aria-controls="menu-principal"
            onClick={() => setOuvert(!ouvert)}
          >
            {ouvert ? 'Fermer' : 'Menu'}
          </button>
        </div>
        <div className="barre-corps" id="menu-principal">
          <nav className="navigation" aria-label="Navigation principale">
            {gestionnaire ? (
              <>
                <p className="groupe">Au quotidien</p>
                <NavLink to="/" end>
                  Tableau de bord
                </NavLink>
                <NavLink to="/commandes">Commandes</NavLink>
                <NavLink to="/rapports">Rapports Canal+</NavLink>
                <NavLink to="/ecarts">Écarts</NavLink>
                <p className="groupe">Stock</p>
                <NavLink to="/entrepots">Entrepôts</NavLink>
                <NavLink to="/points-de-vente">Points de vente</NavLink>
                <NavLink to="/decodeurs">Décodeurs transférés</NavLink>
                {utilisateur.role === 'ADMIN' && (
                  <>
                    <p className="groupe">Administration</p>
                    <NavLink to="/utilisateurs">Utilisateurs</NavLink>
                  </>
                )}
              </>
            ) : (
              <>
                <NavLink to="/" end>
                  Accueil
                </NavLink>
                <NavLink to="/commandes">Commandes à préparer</NavLink>
              </>
            )}
          </nav>
          <div className="compte">
            <div className="compte-identite">
              <strong>{utilisateur.nom}</strong>
              <span>{LIBELLE_ROLE[utilisateur.role]}</span>
            </div>
            <div className="compte-actions">
              <NavLink to="/mot-de-passe">Mot de passe</NavLink>
              <button type="button" onClick={deconnecter}>
                Déconnexion
              </button>
            </div>
          </div>
        </div>
      </header>
      <main className="contenu">
        <Outlet />
      </main>
    </div>
  )
}
