import { describe, expect, it } from 'vitest';
import { animalMatchesQuery } from './animalSearch';

describe('animalMatchesQuery', () => {
  const rambo = {
    name: 'Rambo',
    breed_name: 'Mestizo',
    coat_color: 'Negro',
    residence: 'Palermo',
    contact_name: 'Sebastián',
    contact_phone: '1158357797',
  };

  it('matches empty query', () => {
    expect(animalMatchesQuery(rambo, '')).toBe(true);
  });

  it('matches name without accents', () => {
    expect(animalMatchesQuery(rambo, 'rambo')).toBe(true);
    expect(animalMatchesQuery({ name: 'Canela' }, 'cané')).toBe(true);
  });

  it('matches owner and phone', () => {
    expect(animalMatchesQuery(rambo, 'sebastian')).toBe(true);
    expect(animalMatchesQuery(rambo, '5835')).toBe(true);
  });

  it('rejects unrelated query', () => {
    expect(animalMatchesQuery(rambo, 'luna')).toBe(false);
  });
});
