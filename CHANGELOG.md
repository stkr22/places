# Changelog

## [0.3.1](https://github.com/stkr22/places/compare/v0.3.0...v0.3.1) (2026-12-28)


### Bug Fixes

* never guess travel times ([#7](https://github.com/stkr22/places/issues/7)) ([2bbc8ec](https://github.com/stkr22/places/commit/2bbc8ecd898290326b95791f16b59bedb359092b))

## [0.3.0](https://github.com/stkr22/places/compare/v0.2.0...v0.3.0) (2026-12-28)


### Features

* give the worker a shared secret instead of a user's token ([#3](https://github.com/stkr22/places/issues/3)) ([ca15dec](https://github.com/stkr22/places/commit/ca15decc8a08b436855aa80351875e1384869086))
* make the region a filter of its own ([#4](https://github.com/stkr22/places/issues/4)) ([ddb5ed0](https://github.com/stkr22/places/commit/ddb5ed0f82664d8ccde2174f1638e4b183a0ea16))
* say what an address or region match is ([#6](https://github.com/stkr22/places/issues/6)) ([1a60e34](https://github.com/stkr22/places/commit/1a60e341752adc9a3462b037518b0021aa1e4b2d))

## [0.2.0](https://github.com/stkr22/places/compare/v0.1.0...v0.2.0) (2026-12-28)


### Features

* add a Helm chart on the bjw-s common library ([b81f5fd](https://github.com/stkr22/places/commit/b81f5fdf9fc01a96794dd6263dee05c22d568bc4))
* add the map, place pages and collections ([9684916](https://github.com/stkr22/places/commit/968491651b90db7c1c245b22d63139cedfafe492))
* add the places app ([6e1e1bd](https://github.com/stkr22/places/commit/6e1e1bd12f5113df15ce9de36cf1bd5dab1315fb))
* arrange photos, with the first one as the cover ([73b89ca](https://github.com/stkr22/places/commit/73b89cae06f82a90ed3b40c0fcbe853f4a0c1c31))
* ask about unclear matches only on request ([99663a9](https://github.com/stkr22/places/commit/99663a9db8a04a3d1abc083b4e96bed0a39f7220))
* fill in hours and tags from OpenStreetMap ([39ccca4](https://github.com/stkr22/places/commit/39ccca44f7b0bc935e521ef0c7f897a4a5c52825))
* find places around a city and sort them into collections with one tap ([13f5439](https://github.com/stkr22/places/commit/13f5439a4728a7062831a6f0e1778a55a31b3652))
* flag doubtful entries and keep checked hours and borders ([39e66e1](https://github.com/stkr22/places/commit/39e66e1a8b290eb2f03fb7a47fc4ae27705e6026))
* let phones and desktops install the app ([3f7afc1](https://github.com/stkr22/places/commit/3f7afc164262aeba5926a088f2a7353ec2c6676f))
* let the environment set where the map starts ([e7bc8ee](https://github.com/stkr22/places/commit/e7bc8ee90e288d2cae9a4d4b1dc8b6795166386d))
* make the MCP server fit for small models ([cde9de2](https://github.com/stkr22/places/commit/cde9de23d21a5fc57a17545ad78782286104cbc3))
* mark places as closed, for good or for now ([c5622db](https://github.com/stkr22/places/commit/c5622db9d8098357b37625fb11b20527a6cd9935))
* match places by their local names too ([1432fdd](https://github.com/stkr22/places/commit/1432fdd3087027e8f0c89e09670c5e773b0c3894))
* nest collections, keep the map in place and accept map links ([de66db2](https://github.com/stkr22/places/commit/de66db25ecda72cfbdad0797f152b0eb2ae83235))
* price levels, bills and searching within the borders of a city ([40d0db2](https://github.com/stkr22/places/commit/40d0db202624a32bfa4e6d810ec5cf5827227885))
* rank Apple Maps between a place's website and OpenStreetMap ([fd9c05b](https://github.com/stkr22/places/commit/fd9c05b6af4e89fc495643da5c07d7a9dcfbb094))
* say what the price levels stand for ([289f754](https://github.com/stkr22/places/commit/289f75413751ad508978c5169792923d80be6a63))
* show descriptions and reviews from outside sources ([ab86c46](https://github.com/stkr22/places/commit/ab86c46a818fc0367c501bdf7f57c32bf8162f9d))
* show where opening hours come from ([49d9c55](https://github.com/stkr22/places/commit/49d9c55aa29ad7590a97afde988dff28950aaa0e))
* store places, search them and serve them to agents ([e081cf9](https://github.com/stkr22/places/commit/e081cf90a6e22fec56fd37398a963004ecbe6e9e))


### Bug Fixes

* close gaps found in the final review ([a4de03a](https://github.com/stkr22/places/commit/a4de03a62959306684973936f3ad9964b2ccc12d))
* highlight the chosen city ([dfd3f82](https://github.com/stkr22/places/commit/dfd3f82cda7e8f536a238c8908707b074ab1ef6e))
* keep input and photos through slips and bad reception ([4804580](https://github.com/stkr22/places/commit/4804580d7554870a29be9370c448c58453932169))
* keep parallel changes and imports from losing data ([b040847](https://github.com/stkr22/places/commit/b040847895c1ba54050b68c2371cb4f55b415dcf))
* keep typed input, photos and focus where people expect them ([5a83cae](https://github.com/stkr22/places/commit/5a83caef1843f8e8ba9bcde56ac4d00ca6e09ba5))
* say correctly where the cover photo is shown ([e36a333](https://github.com/stkr22/places/commit/e36a333eb957facd770a2df6fa968444a3e1368a))
* send the operator's contact to the geocoder only if set ([745ffcc](https://github.com/stkr22/places/commit/745ffcc8a3d94d4180bb1db9697dc3695877205a))


### Documentation

* describe the app and what its deployment needs ([d85cb0a](https://github.com/stkr22/places/commit/d85cb0aecdd63d490071ba3b1450a4ed19f589bb))
