import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { accessible } from '../api'
import { useAuth } from '../auth'

/** Un lien vers une page de l'application, rendu en simple texte si le profil ne peut pas l'ouvrir. */
export default function Lien(props: { to: string; className?: string; children: ReactNode }) {
  const { utilisateur } = useAuth()
  if (utilisateur && accessible(utilisateur.role, props.to)) {
    return (
      <Link to={props.to} className={props.className}>
        {props.children}
      </Link>
    )
  }
  return <span className={props.className ? `${props.className} sans-lien` : 'sans-lien'}>{props.children}</span>
}
