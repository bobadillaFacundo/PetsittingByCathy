import {
  CARE_OPTIONS,
  INTAKE_BOOL_DEFAULTS,
  TRAIT_OPTIONS,
  careLabels,
} from '../../lib/animalProfile';

export { SPECIES_INFO } from '../../lib/animalProfile';

export function emptyForm(daycareOnly, speciesId = '') {
  return {
    name: '',
    species_id: speciesId,
    breed_id: '',
    sex: 'M',
    is_castrated: false,
    weight_kg: '',
    is_active: true,
    is_daycare: daycareOnly,
    photo_url: '',
    coat_color: '',
    is_rescue: false,
    age_years: '',
    age_estimate_min: '',
    age_estimate_max: '',
    is_simil_breed: false,
    is_blind: false,
    is_deaf: false,
    no_smell: false,
    has_neurological: false,
    has_involuntary_movements: false,
    is_escapist: false,
    has_attachment_issues: false,
    dog_sociability: '',
    needs_medication: false,
    needs_diapers: false,
    needs_isolation: false,
    needs_muzzle: false,
    has_special_diet: false,
    care_notes: '',
    housing_type: '',
    ...INTAKE_BOOL_DEFAULTS,
    lives_with_dogs_count: '',
    familiar_with_animals: [],
    fears: '',
    destroys_what: '',
    food_brand: '',
    food_amount: '',
    food_times_per_day: '',
    special_diet_details: '',
    intake_vaccines: '',
    intake_medication: '',
    allergies: '',
    health_issues: '',
    contact_name: '',
    contact_phone: '',
    contact_email: '',
    contact_notes: '',
    residence: '',
  };
}

export function formatAge(m) {
  if (m.is_rescue) {
    const min = m.age_estimate_min;
    const max = m.age_estimate_max;
    if (min != null && max != null) return `~${min}–${max} años`;
    if (min != null) return `desde ~${min} años`;
    if (max != null) return `hasta ~${max} años`;
    return 'Edad estimada';
  }
  if (m.age_years != null && m.age_years !== '') return `${m.age_years} años`;
  return null;
}

export function traitLabels(m) {
  return [
    ...TRAIT_OPTIONS.filter((t) => m[t.key]).map((t) => t.label),
    ...careLabels(m),
  ];
}

export { CARE_OPTIONS, TRAIT_OPTIONS };
