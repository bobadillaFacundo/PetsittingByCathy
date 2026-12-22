import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import AnimalProfileFacts from './AnimalProfileFacts';

const animal = {
  name: 'Rambo',
  species_id: 1,
  species_name: 'Perros',
  sex: 'M',
  is_castrated: true,
  food_brand: 'Excellent',
  contact_name: 'Sebas',
  contact_phone: '1158357797',
  contact_email: 'sebas@example.com',
  contact_notes: 'Llamar después de las 18',
};

describe('AnimalProfileFacts personal contact', () => {
  it('hides phone and email on the non-admin profile', () => {
    render(<AnimalProfileFacts animal={animal} />);
    expect(screen.queryByText(/1158357797/)).not.toBeInTheDocument();
    expect(screen.queryByText(/sebas@example.com/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Sebas/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Llamar después de las 18/)).not.toBeInTheDocument();
    expect(screen.getByText('Excellent')).toBeInTheDocument();
  });

  it('shows phone and email when admin view asks for contact', () => {
    render(<AnimalProfileFacts animal={animal} showContact />);
    expect(screen.getByText(/1158357797/)).toBeInTheDocument();
    expect(screen.getByText(/sebas@example.com/)).toBeInTheDocument();
    expect(screen.getByText(/Sebas/)).toBeInTheDocument();
    expect(screen.getByText(/Llamar después de las 18/)).toBeInTheDocument();
  });
});
