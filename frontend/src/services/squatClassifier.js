import { PREPROCESSING_VERSION } from './poseVector'

const base = (import.meta.env?.BASE_URL || '/').replace(/\/$/, '')
let forestRequest

export function scoreSquat(forest, vector) {
  const features = vector.map(Math.fround)
  const totals = forest.classes.map(() => 0)
  for (const tree of forest.trees) {
    let node = tree[0]
    while (node.length === 4) {
      const [feature, threshold, left, right] = node
      node = tree[features[feature] <= threshold ? left : right]
    }
    node.forEach((value, index) => { totals[index] += value })
  }
  const index = totals.indexOf(Math.max(...totals))
  return { label: forest.classes[index], score: totals[index] / forest.trees.length }
}

export async function classifySquat(vector) {
  if (!forestRequest) {
    forestRequest = fetch(base + '/models/squat-random-forest.json')
      .then((response) => {
        if (!response.ok) throw new Error('No se pudo cargar el clasificador.')
        return response.json()
      })
      .then((forest) => {
        if (forest.version !== PREPROCESSING_VERSION || !forest.trees?.length) {
          throw new Error('Clasificador incompatible.')
        }
        return forest
      })
      .catch((error) => {
        forestRequest = null
        throw error
      })
  }
  return scoreSquat(await forestRequest, vector)
}
