import { useTheme } from "../../context/ThemeContext";
import { Icon } from "../ui/Icon";

export function SignInHero({ role }: { role: "buyer" | "seller" }) {
  const { darkMode } = useTheme();
  return <aside className="signin-hero">
    <div className="signin-hero-grid" aria-hidden="true" />
    <div className="signin-hero-content">
      <div className="signin-copy-stack">
        {(["buyer", "seller"] as const).map((mode) => <div key={mode} className={`signin-copy ${role === mode ? "is-active" : ""}`} aria-hidden={role !== mode}>
          <h2>{mode === "buyer" ? <>Your shopping,<br />all in <em>one place.</em></> : <>Grow your business,<br /><em>effortlessly.</em></>}</h2>
          <p>{mode === "buyer" ? "Manage your wallet, keep track of orders, and discover your next favorite items." : "Manage listings, track earnings, fulfill orders, and scale your storefront worldwide."}</p>
        </div>)}
      </div>
      <div className="signin-showcase">
        <div className="signin-dashboard is-active">
          <div className="grid" role="img" aria-label={`Cartord ${role} dashboard preview with sample data`}>
            <img src={role === "seller" ? "/auth-seller-dashboard-preview.png" : "/auth-dashboard-preview.png"} width={1440} height={1080} alt="" aria-hidden="true" className={`auth-dashboard-image col-start-1 row-start-1 w-full ${darkMode ? "opacity-0" : "opacity-100"}`} />
            <img src={role === "seller" ? "/auth-seller-dashboard-preview-dark.png" : "/auth-dashboard-preview-dark.png"} width={1440} height={1080} alt="" aria-hidden="true" className={`auth-dashboard-image col-start-1 row-start-1 w-full ${darkMode ? "opacity-100" : "opacity-0"}`} />
          </div>
        </div>
        <div className="signin-float signin-float-order"><span className="signin-float-icon"><Icon name="check" size={15} /></span><div><b>{role === "buyer" ? "Order #81a2c098 confirmed" : "A new order just landed"}</b><small>{role === "buyer" ? "Another great find, all yours" : "Your storefront is growing"}</small></div></div>
        <div className="signin-float signin-float-wallet"><span className="signin-float-icon"><Icon name="wallet" size={17} /></span><div><b>{role === "buyer" ? "+$120.00" : "+$340.00"}</b><small>{role === "buyer" ? "Wallet funded" : "Payout received"}</small></div></div>
        <div className="signin-float signin-float-rating"><span>★</span><b>4.9</b><small>{role === "buyer" ? "Buyer rating" : "Store rating"}</small></div>
      </div>
      <div className="signin-trust"><div className="signin-avatars" aria-hidden="true">{["AO", "MK", "JL", "SR"].map((name, i) => <span key={name} className={`art-${i}`}>{name}</span>)}</div><p>Trusted by <strong>2,500+</strong><br />buyers and sellers on Cartord</p></div>
    </div>
  </aside>;
}
