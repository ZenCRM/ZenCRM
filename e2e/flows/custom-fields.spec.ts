import { test, expect } from '../fixtures';

test('admin configures choices and the client form preserves all selections', async ({ adminPage: page, uniqueName, api }) => {
  test.slow();
  page.setDefaultTimeout(12000);
  const label = uniqueName('Segment');
  const name = uniqueName('Firma');
  await page.goto('/#settings');
  await page.getByRole('button', { name: 'Pola własne', exact: true }).click();
  const editor = page.locator('form').filter({ has: page.getByRole('button', { name: 'Dodaj pole', exact: true }) });
  await editor.getByLabel('Nazwa pola').fill(label);
  await editor.getByLabel('Typ', { exact: true }).selectOption('multiselect');
  await editor.getByLabel('Opcje wyboru').fill('Detal\nHurt\nEksport');
  await editor.getByRole('button', { name: 'Dodaj pole', exact: true }).click();
  const row = page.getByRole('row').filter({ hasText: label });
  await row.getByTitle('Edytuj pole').click();
  const options = page.getByLabel('Opcje wyboru', {exact: true}).last();
  await expect(options).toHaveValue('Detal\nHurt\nEksport');
  await options.fill('Detal\nHurt\nEksport\nOnline');
  await page.getByRole('button', {name: 'Zapisz', exact: true}).click();
  await expect(row).toContainText('Online');
  for (const kind of ['select', 'radio']) {
    await api.post('/custom-fields', { entity: 'clients', label: label + kind, kind, options: ['A', 'B'] });
  }
  const typed = {
    email: 'mail@example.com', phone: '+48 111 222 333', url: 'https://example.com',
    integer: '-5', currency: '12.30', percent: '45', time: '10:30', datetime: '2026-09-11T12:15',
  };
  for (const kind of Object.keys(typed)) {
    await api.post('/custom-fields', { entity: 'clients', label: label + kind, kind });
  }
  for (const kind of ['color', 'rating']) {
    await api.post('/custom-fields', { entity: 'clients', label: label + kind, kind });
  }
  await page.goto('/#clients');
  await page.getByRole('button', { name: '+ Dodaj klienta' }).click();
  await page.getByRole('textbox', { name: 'Nazwa', exact: true }).fill(name);
  const group = page.getByRole('group', {name: label, exact: true});
  await group.getByLabel('Detal').check();
  await group.getByLabel('Eksport').check();
  await page.getByRole('combobox', { name: label + 'select', exact: true }).selectOption('B');
  await page.getByRole('group', {name: label + 'radio'}).getByLabel('A', {exact: true}).check();
  for (const [kind, value] of Object.entries(typed)) {
    await page.getByLabel(label + kind, {exact: true}).fill(value);
  }
  await page.getByLabel(label + 'color HEX', {exact:true}).fill('#fab321');
  await page.getByRole('combobox', {name: label + 'rating'}).selectOption('4');
  await page.getByRole('button', { name: 'Zapisz', exact: true }).click();
  await expect(group).toBeHidden();
  await page.getByRole('textbox', { name: 'Szukaj klienta...' }).fill(name);
  await page.getByRole('row').filter({hasText: name}).getByRole('button', { name: 'Edytuj' }).click();
  for (const [kind, value] of Object.entries(typed)) {
    await expect(page.getByLabel(label + kind, {exact: true})).toHaveValue(value);
  }
  await expect(group.getByLabel('Detal')).toBeChecked();
  await expect(group.getByLabel('Eksport')).toBeChecked();
  await expect(page.getByLabel(label + 'color HEX', {exact:true})).toHaveValue('#fab321');
  await expect(page.getByRole('combobox', {name: label + 'rating'})).toHaveValue('4');
  await expect(group.getByLabel('Hurt')).not.toBeChecked();
  await expect(page.getByRole('combobox', { name: label + 'select', exact: true })).toHaveValue('B');
  await expect(page.getByRole('group', {name: label + 'radio'}).getByLabel('A', {exact: true})).toBeChecked();
  const client = (await api.get<{clients: {id:number}[]}>('/clients?search=' + encodeURIComponent(name))).clients[0];
  await page.goto('/workspace.html#values');
  await page.getByLabel('Element').selectOption('clients');
  await page.getByRole('combobox', {name:'Rekord', exact:true}).selectOption(String(client.id));
  await expect(page.getByLabel('Eksport', {exact:true})).toBeChecked();
  await page.goto('/#settings');
  await page.getByRole('button', {name: 'Wartości pól', exact:true}).click();
  await page.getByRole('combobox', {name:'Wybierz rekord'}).selectOption(String(client.id));
  await expect(group.getByLabel('Detal')).toBeChecked();
  await group.getByLabel('Online').check();
  await page.getByRole('button', {name: 'Zapisz wartości pól'}).click();
  await expect(page.getByText('Zapisano wartości pól własnych')).toBeVisible();
});
