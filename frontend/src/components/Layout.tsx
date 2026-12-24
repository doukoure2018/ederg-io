import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { api, LIBELLE_ROLE, type TableauDeBord } from '../api'
import { useAuth } from '../auth'
import Icone, { type NomIcone } from './Icone'

interface Lien {
  vers: string
  libelle: string
  icone: NomIcone
  fin?: boolean
  /** Nombre de choses qui attendent derrière ce lien : affiché en pastille. */
  attente?: number
}

const AUJOURD_HUI = new Intl.DateTimeFormat('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })

function initiales(nom: string): string {
  const mots = nom.trim().split(/\s+/)
  return ((mots[0]?.[0] ?? '') + (mots.length > 1 ? mots[mots.length - 1][0] : '')).toUpperCase()
}

export default function Layout() {
  const { utilisateur, deconnecter } = useAuth()
  const [menu, setMenu] = useState(false)
  const [compte, setCompte] = useState(false)
  const refCompte = useRef<HTMLDivElement>(null)
  const { pathname } = useLocation()

  // Changer de page referme le menu du téléphone et celui du compte.
  useEffect(() => {
    setMenu(false)
    setCompte(false)
  }, [pathname])

  useEffect(() => {
    if (!compte) return
    const fermer = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !refCompte.current?.contains(e.target as Node)) setCompte(false)
    }
    document.addEventListener('pointerdown', fermer)
    document.addEventListener('keydown', fermer)
    return () => {
      document.removeEventListener('pointerdown', fermer)
      document.removeEventListener('keydown', fermer)
    }
  }, [compte])

  // Ce qui attend le gestionnaire, rappelé dans le menu. Relu à chaque changement de page.
  const [attente, setAttente] = useState({ commandes: 0, ecarts: 0 })
  const suit = !!utilisateur && utilisateur.role !== 'SUIVI_ENTREPOT'
  useEffect(() => {
    if (!suit) return
    api<TableauDeBord>('/api/tableau-de-bord?jours=1')
      .then((t) => setAttente({ commandes: t.a_faire.commandes_a_valider, ecarts: t.a_faire.ecarts_a_traiter }))
      .catch(() => undefined)
  }, [suit, pathname])

  if (!utilisateur) return null
  const gestionnaire = utilisateur.role !== 'SUIVI_ENTREPOT'

  const groupes: { titre?: string; liens: Lien[] }[] = gestionnaire
    ? [
        {
          titre: 'Au quotidien',
          liens: [
            { vers: '/', libelle: 'Tableau de bord', icone: 'accueil', fin: true },
            { vers: '/commandes', libelle: 'Commandes', icone: 'commandes', attente: attente.commandes },
            { vers: '/rapports', libelle: 'Rapports Canal+', icone: 'rapports' },
            { vers: '/ecarts', libelle: 'Écarts', icone: 'ecarts', attente: attente.ecarts },
            { vers: '/performances', libelle: 'Performances', icone: 'tendance' },
            { vers: '/suivi-mensuel', libelle: 'Suivi mensuel', icone: 'objectif' },
          ],
        },
        {
          titre: 'Stock',
          liens: [
            { vers: '/entrepots', libelle: 'Entrepôts', icone: 'entrepots' },
            { vers: '/points-de-vente', libelle: 'Points de vente', icone: 'pdv' },
            { vers: '/decodeurs', libelle: 'Décodeurs transférés', icone: 'decodeurs' },
          ],
        },
        ...(utilisateur.role === 'ADMIN'
          ? [{ titre: 'Administration', liens: [{ vers: '/utilisateurs', libelle: 'Utilisateurs', icone: 'utilisateurs' as NomIcone }] }]
          : []),
      ]
    : [
        {
          liens: [
            { vers: '/', libelle: 'Accueil', icone: 'accueil', fin: true },
            { vers: '/commandes', libelle: 'Commandes à préparer', icone: 'commandes' },
          ],
        },
      ]

  // Barre du bas sur téléphone : les écrans de tous les jours, le reste derrière « Plus ».
  const onglets: Lien[] = gestionnaire
    ? [
        { vers: '/', libelle: 'Accueil', icone: 'accueil', fin: true },
        { vers: '/commandes', libelle: 'Commandes', icone: 'commandes' },
        { vers: '/rapports', libelle: 'Rapports', icone: 'rapports' },
        { vers: '/points-de-vente', libelle: 'Points de vente', icone: 'pdv' },
      ]
    : [
        { vers: '/', libelle: 'Accueil', icone: 'accueil', fin: true },
        { vers: '/commandes', libelle: 'Commandes', icone: 'commandes' },
      ]

  return (
    <div className="coquille">
      <aside className={menu ? 'barre ouverte' : 'barre'} id="menu-principal">
        <div className="barre-tete">
          <NavLink to="/" className="marque">
            <img src="/icone.svg" alt="" width="30" height="30" />
            EDERG Stock
          </NavLink>
          <button type="button" className="barre-fermer" aria-label="Fermer le menu" onClick={() => setMenu(false)}>
            <Icone nom="fermer" />
          </button>
        </div>
        <div className="barre-profil">
          <span className="avatar" aria-hidden="true">
            {initiales(utilisateur.nom)}
          </span>
          <span>
            <strong>{utilisateur.nom}</strong>
            <span>{LIBELLE_ROLE[utilisateur.role]}</span>
          </span>
        </div>
        <nav className="navigation" aria-label="Navigation principale">
          {groupes.map((g, i) => (
            <div className="groupe" key={g.titre ?? i}>
              {g.titre && <p>{g.titre}</p>}
              {g.liens.map((l) => (
                <NavLink key={l.vers} to={l.vers} end={l.fin}>
                  <span className="nav-icone">
                    <Icone nom={l.icone} taille={18} />
                  </span>
                  <span className="nav-libelle">{l.libelle}</span>
                  {!!l.attente && (
                    <span className="nav-attente" title={`${l.attente} à traiter`}>
                      {l.attente}
                    </span>
                  )}
                </NavLink>
              ))}
            </div>
          ))}
          <div className="groupe groupe-compte">
            <p>Mon compte</p>
            <NavLink to="/code-pin">
              <Icone nom="cle" />
              Code PIN
            </NavLink>
            <NavLink to="/mot-de-passe">
              <Icone nom="cadenas" />
              Mot de passe
            </NavLink>
            <button type="button" onClick={deconnecter}>
              <Icone nom="sortie" />
              Déconnexion
            </button>
          </div>
        </nav>
        <button type="button" className="barre-sortie" onClick={deconnecter}>
          <Icone nom="sortie" taille={18} />
          Déconnexion
        </button>
      </aside>

      <div className="scene">
        <header className="haut">
          <NavLink to="/" className="marque haut-marque">
            <img src="/icone.svg" alt="" width="28" height="28" />
            EDERG Stock
          </NavLink>
          <p className="haut-date">
            <Icone nom="calendrier" taille={18} />
            {AUJOURD_HUI.format(new Date())}
          </p>
          <button
            type="button"
            className="haut-actualiser"
            title="Recharger la page et prendre la dernière version de l’application"
            onClick={() => window.location.reload()}
          >
            <Icone nom="actualiser" taille={18} />
            <span>Actualiser</span>
          </button>
          <div className="compte" ref={refCompte}>
            <button
              type="button"
              className="compte-bouton"
              aria-expanded={compte}
              aria-haspopup="menu"
              onClick={() => setCompte(!compte)}
            >
              <span className="avatar" aria-hidden="true">
                {initiales(utilisateur.nom)}
              </span>
              <span className="compte-identite">
                <strong>{utilisateur.nom}</strong>
                <span>{LIBELLE_ROLE[utilisateur.role]}</span>
              </span>
            </button>
            {compte && (
              <div className="compte-menu" role="menu">
                <p>
                  <strong>{utilisateur.nom}</strong>
                  <span>{LIBELLE_ROLE[utilisateur.role]}</span>
                </p>
                <NavLink to="/code-pin" role="menuitem">
                  <Icone nom="cle" taille={18} />
                  Code PIN
                </NavLink>
                <NavLink to="/mot-de-passe" role="menuitem">
                  <Icone nom="cadenas" taille={18} />
                  Mot de passe
                </NavLink>
                <button type="button" role="menuitem" onClick={deconnecter}>
                  <Icone nom="sortie" taille={18} />
                  Déconnexion
                </button>
              </div>
            )}
          </div>
        </header>
        <main className="contenu">
          <Outlet />
        </main>
      </div>

      <nav className="onglets" aria-label="Navigation rapide">
        {onglets.map((l) => (
          <NavLink key={l.vers} to={l.vers} end={l.fin}>
            <Icone nom={l.icone} taille={22} />
            {l.libelle}
          </NavLink>
        ))}
        <button type="button" aria-expanded={menu} aria-controls="menu-principal" onClick={() => setMenu(true)}>
          <Icone nom="plus" taille={22} />
          Plus
        </button>
      </nav>
    </div>
  )
}
