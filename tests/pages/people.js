// The people on the sample outreach list, shared by the list and each profile. Every name is made up.
window.PEOPLE = [
  ['Jane Doe', 'Boston', 'United States', true],
  ['John Roe', 'Toronto', 'Canada', false],
  ['Ann Poe', 'Austin', 'United States', true],
  ['Sam Loe', 'London', 'United Kingdom', true],
  ['Kim Moe', 'Vancouver', 'Canada', true],
  ['Lee Noe', 'Berlin', 'Germany', true],
  ['Max Zoe', 'Chicago', 'United States', false],
  ['Eve Coe', 'Montreal', 'Canada', false],
  ['Ray Voe', 'Dublin', 'Ireland', false],
  ['Ivy Foe', 'Denver', 'United States', false],
  ['Ben Goe', 'Calgary', 'Canada', false],
  ['Zed Hoe', 'Seattle', 'United States', false],
].map(([name, city, country, done], i) => ({
  id: 'q' + (i + 1), name, city, country, done,
  message: 'Hi ' + name.split(' ')[0] + ', I saw your work and would love to connect.',
}))
