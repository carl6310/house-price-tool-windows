const fallbackDelay = 350

function wait(ms = fallbackDelay) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function createMockApi() {
  let lastOutput = ''
  let normalizedOutput = ''

  const dispatch = (type, payload = {}) => {
    window.dispatchEvent(
      new CustomEvent('pywebview-event', {
        detail: { type, ...payload },
      }),
    )
  }

  return {
    async browse_file() {
      await wait()
      return '/Users/gtjunshi/Desktop/house-price-tool/outputs/示例一房一价.xlsx'
    },
    async get_settings() {
      return {
        interval: '50',
        all_sheets: true,
      }
    },
    async save_settings() {},
    async browse_output_folder() {
      await wait()
      return '/Users/gtjunshi/Desktop/house-price-tool/outputs'
    },
    async get_output_hint(filePath) {
      return filePath ? '/Users/gtjunshi/Desktop/house-price-tool/outputs' : 'outputs'
    },
    async normalize(filePath, allSheets) {
      dispatch('progress', { status: '正在识别工作表...' })
      dispatch('log', { message: `读取文件: ${filePath}` })
      await wait(700)
      normalizedOutput = '/Users/gtjunshi/Desktop/house-price-tool/outputs/示例一房一价_整理后.xlsx'
      lastOutput = normalizedOutput
      dispatch('log', { message: allSheets ? '扫描全部工作表' : '只扫描首个可识别工作表' })
      dispatch('log', { message: '标准表生成完成' })
      dispatch('normalized', {
        path: normalizedOutput,
        sheets: ['标准表_整理后'],
        converted: [
          {
            source_sheet: '一房一价',
            output_sheet: '标准表_整理后',
            parser: 'mock',
            rows: 128,
          },
        ],
        skipped: [
          {
            source_sheet: '说明',
            reason: '未匹配到支持的表格结构',
          },
        ],
        message: `整理完成: ${normalizedOutput}`,
      })
    },
    async analyze(sheetName, interval) {
      dispatch('progress', { status: '正在生成分析表...' })
      dispatch('log', { message: `分析工作表: ${sheetName}，区间 ${interval} 万元` })
      await wait(600)
      dispatch('analyzed', {
        message: `分析完成: ${normalizedOutput}`,
        summary: {
          total_units: 128,
          buildings: 4,
          unit_types: 6,
          total_area: 12345.67,
          min_price: 320,
          max_price: 1280,
          price_range: '320万 ~ 1280万',
          area_range: '78.5㎡ ~ 143.2㎡',
        },
        output_path: normalizedOutput,
      })
    },
    async get_quality() {
      return {
        total: 128,
        complete: 108,
        missing: 20,
        required: [],
        advice: '请打开 Excel 补齐户型，保存后点击刷新校验。',
      }
    },
    async get_analyzable_sheets() {
      return normalizedOutput ? ['标准表_整理后', '2号楼_整理后', '3号楼_整理后'] : []
    },
    async get_sheet_summary() {
      return {
        total_units: 128,
        buildings: 4,
        unit_types: 6,
        total_area: 12345.67,
        min_price: 320,
        max_price: 1280,
        price_range: '320万 ~ 1280万',
        area_range: '78.5㎡ ~ 143.2㎡',
      }
    },
    async get_preview() {
      return {
        columns: ['序号', '幢号', '单元号', '室号', '面积', '单价', '总价', '户型'],
        rows: [
          ['1', '1', '1', '101', '98.32', '58732', '578.02', '三房'],
          ['2', '1', '1', '102', '89.45', '56891', '508.76', '三房'],
          ['3', '1', '1', '103', '89.45', '57210', '511.55', ''],
          ['4', '1', '1', '104', '119.23', '60120', '716.56', '四房'],
          ['5', '1', '2', '201', '98.32', '59102', '581.05', '三房'],
          ['6', '1', '2', '202', '89.45', '57380', '513.41', ''],
          ['7', '1', '2', '203', '89.45', '57680', '516.10', '三房'],
          ['8', '1', '2', '204', '119.23', '60980', '726.76', ''],
        ],
      }
    },
    async open_file() {},
    async open_folder() {},
    async get_last_output() {
      return lastOutput || null
    },
    async get_normalized_output() {
      return normalizedOutput || null
    },
    async preload() {},
  }
}

function dispatchBackendError(message) {
  window.dispatchEvent(
    new CustomEvent('pywebview-event', {
      detail: { type: 'error', message },
    }),
  )
}

function createUnavailableApi() {
  const message = '桌面后端还没有连接成功，请关闭窗口后重新打开房价整理工作台.app。'

  return {
    async browse_file() {
      dispatchBackendError(message)
      return null
    },
    async get_settings() {
      return {
        interval: '50',
        all_sheets: true,
      }
    },
    async save_settings() {},
    async browse_output_folder() {
      dispatchBackendError(message)
      return null
    },
    async get_output_hint() {
      return 'outputs'
    },
    async normalize() {
      dispatchBackendError(message)
    },
    async analyze() {
      dispatchBackendError(message)
    },
    async get_quality() {
      return {
        total: 0,
        complete: 0,
        missing: 0,
        required: [],
        advice: '桌面后端未连接，无法读取文件。',
      }
    },
    async get_analyzable_sheets() {
      return []
    },
    async get_sheet_summary() {
      return {}
    },
    async get_preview() {
      return { columns: [], rows: [] }
    },
    async open_file() {
      dispatchBackendError(message)
    },
    async open_folder() {
      dispatchBackendError(message)
    },
    async get_last_output() {
      return null
    },
    async get_normalized_output() {
      return null
    },
    async preload() {},
  }
}

function pywebviewApi() {
  return window.pywebview?.api || null
}

export function waitForApi() {
  const existing = pywebviewApi()
  if (existing) {
    return Promise.resolve(existing)
  }

  if (import.meta.env.DEV) {
    return Promise.resolve(createMockApi())
  }

  return new Promise((resolve) => {
    let resolved = false

    const finish = (api) => {
      if (resolved) return
      resolved = true
      window.clearInterval(pollTimer)
      window.clearTimeout(timeoutTimer)
      window.removeEventListener('pywebviewready', onReady)
      resolve(api)
    }

    const resolveIfReady = () => {
      const api = pywebviewApi()
      if (api) {
        finish(api)
        return true
      }
      return false
    }

    const onReady = () => {
      resolveIfReady()
    }

    const pollTimer = window.setInterval(resolveIfReady, 100)
    const timeoutTimer = window.setTimeout(() => {
      finish(createUnavailableApi())
    }, 10000)

    window.addEventListener('pywebviewready', onReady)
    resolveIfReady()
  })
}
