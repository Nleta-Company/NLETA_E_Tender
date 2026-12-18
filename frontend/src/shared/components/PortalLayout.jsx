import { Outlet } from 'react-router-dom';
import Header from '../../main-website/components/Header';
import Footer from '../../main-website/components/Footer';

export default function PortalLayout() {
  return (
    <>
      <Header />
      <main id="main-content">
        <Outlet />
      </main>
      <Footer />
    </>
  );
}
