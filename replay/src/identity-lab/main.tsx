import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { Lab } from './Lab';
import './lab.css';

const root = document.getElementById('root');
if (!root) throw new Error('élément #root absent');
createRoot(root).render(
  <StrictMode>
    <Lab />
  </StrictMode>,
);
