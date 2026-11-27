import { Link } from "react-router-dom";
import { Compass } from "lucide-react";
import { EmptyState } from "../components/ui/States";
import { Button } from "../components/ui/Button";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <EmptyState
        icon={<Compass size={20} />}
        title="Vista no encontrada"
        description="La ruta solicitada no existe. Vuelve al dashboard para continuar explorando la biblioteca."
        action={
          <Button variant="primary" size="sm">
            <Link to="/dashboard">Ir al dashboard</Link>
          </Button>
        }
      />
    </div>
  );
}
