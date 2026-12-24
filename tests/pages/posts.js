// The suggested posts, shared by the page that shows them and by the 4 forum pages. All of it is made up.
window.POSTS = [
  ['bakers', 'Slow Bakers', 'My first rye loaf took 3 tries',
    'The first 2 came out flat. A longer rise in a cold kitchen fixed the third one. What helped your rye? I use a tin, a damp cloth over it and whatever flour the corner shop has that week.'],
  ['gardens', 'Balcony Gardens', 'Which herbs cope with a north balcony?',
    'Mine gets 2 hours of sun at most. Mint is doing fine and basil gave up. What else should I try? I would like something for soup, and a pot I can forget about for a week in July.'],
  ['maps', 'Paper Maps Club', 'A 1950s road atlas with notes in the margins',
    'Somebody marked every diner they liked in blue pencil. I am tempted to drive the route and see which are left. Has anyone done that with an old atlas, and how much of the old road was still there?'],
  ['keys', 'Quiet Keyboards', 'Felt under the board made more difference than new switches',
    'I spent an evening cutting a sheet to size. The hollow ping is gone, and nobody at home has complained since. If you try it, cut the holes before you glue anything down.'],
].map(([id, forum, title, body]) => ({ id, forum, title, body }))

// every forum is a page of 1 site, reached by its address
window.addressOf = (p) => 'testforum.example/forum.html?f=' + p.id
