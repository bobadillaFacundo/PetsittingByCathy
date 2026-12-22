import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import MascotasCRUD from './MascotasCRUD';
import { authFetch } from '../../lib/api';

vi.mock('../../lib/api', () => ({
  authFetch: vi.fn(),
}));

vi.mock('../../lib/auth', () => ({
  redirectToLogin: vi.fn(),
}));

function jsonResponse(data) {
  return Promise.resolve({
    ok: true,
    status: 200,
    json: async () => data,
  });
}

describe('MascotasCRUD search', () => {
  beforeEach(() => {
    authFetch.mockImplementation((path) => {
      if (String(path).startsWith('/animals/species')) {
        return jsonResponse([
          { id: 1, name: 'Perros' },
          { id: 2, name: 'Gatos' },
        ]);
      }
      if (String(path).startsWith('/animals/breeds')) {
        return jsonResponse([{ id: 10, name: 'Mestizo', species_id: 1 }]);
      }
      if (String(path).startsWith('/animals?')) {
        return jsonResponse([
          { id: 1, name: 'Rambo', species_id: 1, breed_id: 10, is_active: true, is_daycare: false, sex: 'M' },
          { id: 2, name: 'Luna', species_id: 1, breed_id: 10, is_active: true, is_daycare: false, sex: 'F' },
          { id: 3, name: 'Michi', species_id: 2, is_active: true, is_daycare: false, sex: 'F' },
        ]);
      }
      return jsonResponse([]);
    });
  });

  it('filters animals inside the selected species', async () => {
    const user = userEvent.setup();
    render(<MascotasCRUD daycareOnly={false} />);

    await user.click(await screen.findByRole('button', { name: /Perros/i }));
    expect(await screen.findByPlaceholderText(/Buscar por nombre/i)).toBeInTheDocument();
    expect(screen.getAllByText('Rambo').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Luna').length).toBeGreaterThan(0);

    await user.type(screen.getByPlaceholderText(/Buscar por nombre/i), 'rambo');
    expect(screen.getAllByText('Rambo').length).toBeGreaterThan(0);
    expect(screen.queryByText('Luna')).not.toBeInTheDocument();
    expect(screen.getByText(/1 de 2 mascotas/i)).toBeInTheDocument();

    await user.clear(screen.getByPlaceholderText(/Buscar por nombre/i));
    await user.type(screen.getByPlaceholderText(/Buscar por nombre/i), 'zzzz');
    expect(screen.getAllByText(/No hay mascotas que coincidan con la búsqueda/i).length).toBeGreaterThan(0);
  });
});
