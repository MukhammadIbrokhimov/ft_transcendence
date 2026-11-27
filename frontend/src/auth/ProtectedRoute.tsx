import { Navigate, Outlet, useLocation } from "react-router";
import { useAuth } from "./AuthContext";

export default function ProtectedRoute() {
    const { user, isLoading } = useAuth();

    if (isLoading) {
        return <p>Checking authentication...</p>;
    }

    const location = useLocation();

    if (!user) {
        return <Navigate
            to="/login"
            state={{ from: location }}
            replace />;
    }

    return <Outlet />;
}
