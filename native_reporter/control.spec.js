const { test, expect } = require('@playwright/test')

test('ordinary pass', () => {})

test('recovered', ({}, info) => {
  expect(info.retry).toBe(1)
})

test('persistent', () => {
  expect(1).toBe(2)
})

test('tolerated', () => {
  test.fail()
  expect(1).toBe(2)
})

test('initial unexpected pass', ({}, info) => {
  test.fail()
  expect(info.retry).toBe(0)
})
