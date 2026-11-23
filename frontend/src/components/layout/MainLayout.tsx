import { Outlet } from "react-router";

import Header from "./Header";
import Footer from "./Footer";

const MainLayout = () => {
  return (
    <div className="flex min-h-screen flex-col gap-4 px-4">
      <Header />
      <main className="flex w-full flex-1 flex-col gap-4">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
};

export default MainLayout;
