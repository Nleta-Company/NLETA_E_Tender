import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import 'bootstrap/dist/css/bootstrap.min.css';
import App from './App';
import { AuthProvider } from './shared/auth/AuthContext';
import { PortalPreferencesProvider } from './shared/preferences/PortalPreferencesContext';
import './shared/styles/global.css';

ReactDOM.createRoot(document.getElementById('app')).render(
  <React.StrictMode>
    <BrowserRouter>
      <PortalPreferencesProvider>
        <AuthProvider>
          <App />
        </AuthProvider>
      </PortalPreferencesProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
