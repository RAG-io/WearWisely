import { NavLink } from "react-router-dom";

export default function Navbar({ theme, toggleTheme }) {
    return (
        <nav className="navbar">
            <NavLink to="/" className="navbar-brand">
                WearWisely
            </NavLink>

            <div className="navbar-links">
                <NavLink to="/" end className={({ isActive }) => "nav-link" + (isActive ? " active" : "")}>
                    Home
                </NavLink>
                <NavLink to="/how-it-works" className={({ isActive }) => "nav-link" + (isActive ? " active" : "")}>
                    How It Works
                </NavLink>
                <NavLink to="/about" className={({ isActive }) => "nav-link" + (isActive ? " active" : "")}>
                    About
                </NavLink>

                <button
                    type="button"
                    className={"theme-toggle" + (theme === "dark" ? " is-dark" : "")}
                    onClick={toggleTheme}
                    role="switch"
                    aria-checked={theme === "dark"}
                    aria-label="Toggle dark mode"
                    title={theme === "dark" ? "Switch to light" : "Switch to dark"}
                />
            </div>
        </nav>
    );
}
