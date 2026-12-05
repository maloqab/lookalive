// The head is a grid of renders of one face: every direction it can look in. Cross-fading two of them
// gives a double image, because each feature sits in a different place in each. So every pose also
// carries a motion field toward its four neighbours, and the shader slides the neighbouring poses along
// those fields until they line up before it blends them. That is what makes one continuous head turn
// out of a few dozen pictures. A blink repaints only the band around the eyes, from a second atlas.
//
// Everything specific to a character comes from rig.json, written by scripts/build.py.

const VERT = `
attribute vec2 p;
varying vec2 uv;
void main() {
  uv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
  gl_Position = vec4(p, 0.0, 1.0);
}`

const FRAG = `
precision highp float;
varying vec2 uv;
uniform sampler2D head;
uniform sampler2D lids;
uniform sampler2D flow;
uniform vec2 grid;   // poses across and down
uniform vec2 cell;   // the pose up and to the left of the current look
uniform vec2 frac;   // how far along toward the next pose, each way
uniform float lid;   // 0 open, 0.5 half closed, 1 closed
uniform vec4 band;
uniform vec2 ramp;
uniform float reach;
uniform float texel; // half a texel of one pose, so a sample never strays into the pose next door

// The flow atlas is two blocks across (the x and the y of the motion) and four down
// (toward the pose on the right, on the left, below, above).
vec2 motion(vec2 c, float page, vec2 at) {
  vec2 q = (c + clamp(at, 0.004, 0.996)) / grid;
  float x = texture2D(flow, vec2(q.x * 0.5, (page + q.y) * 0.25)).r;
  float y = texture2D(flow, vec2(q.x * 0.5 + 0.5, (page + q.y) * 0.25)).r;
  return (vec2(x, y) * 255.0 - 128.0) / 127.0 * reach;
}

// One pose, slid toward the look actually wanted. go is how far away that look is, in poses.
vec4 pose(vec2 c, vec2 go) {
  vec2 m = abs(go.x) * motion(c, go.x >= 0.0 ? 0.0 : 1.0, uv) + abs(go.y) * motion(c, go.y >= 0.0 ? 2.0 : 3.0, uv);
  vec2 src = clamp(uv - m, texel, 1.0 - texel);
  vec4 col = texture2D(head, (c + src) / grid);
  if (lid > 0.001) {
    vec2 b = (src - band.xy) / band.zw;
    vec2 e = min(b, 1.0 - b);
    float inside = smoothstep(0.0, 0.08, e.x) * smoothstep(0.0, 0.12, e.y);
    if (inside > 0.0) {
      vec2 bb = clamp(b, 0.01, 0.99);
      vec4 halfway = texture2D(lids, vec2((c.x + bb.x) / grid.x, (c.y + bb.y) / (2.0 * grid.y)));
      vec4 shut = texture2D(lids, vec2((c.x + bb.x) / grid.x, (c.y + grid.y + bb.y) / (2.0 * grid.y)));
      vec4 eye = lid < 0.5 ? mix(col, halfway, lid * 2.0) : mix(halfway, shut, lid * 2.0 - 1.0);
      col = mix(col, eye, inside);
    }
  }
  return col;
}

void main() {
  vec2 f = frac;
  vec4 col = (1.0 - f.x) * (1.0 - f.y) * pose(cell, f);
  if (f.x > 0.001) col += f.x * (1.0 - f.y) * pose(cell + vec2(1.0, 0.0), vec2(f.x - 1.0, f.y));
  if (f.y > 0.001) col += (1.0 - f.x) * f.y * pose(cell + vec2(0.0, 1.0), vec2(f.x, f.y - 1.0));
  if (f.x > 0.001 && f.y > 0.001) col += f.x * f.y * pose(cell + vec2(1.0, 1.0), vec2(f.x - 1.0, f.y - 1.0));
  vec2 d = min(uv, 1.0 - uv);
  gl_FragColor = col * smoothstep(ramp.x, ramp.y, min(d.x, d.y));
}`

// A plain image element, not an ImageBitmap: every browser agrees on how an element's alpha is handed to
// WebGL, while bitmap options are honoured unevenly, and a wrong guess there shows as a halo round the hair.
// Decoding is asked for up front so that the upload does not stall the page.
function picture(url, signal) {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.decoding = 'async'
    img.onload = () => {
      // decode() can stay pending for ever in a tab that is not being shown, hence the time limit
      const limit = new Promise((done) => setTimeout(done, 2500))
      Promise.race([img.decode().catch(() => {}), limit]).then(() => resolve(img))
    }
    img.onerror = () => reject(new Error(`could not load ${url}`))
    signal.addEventListener(
      'abort',
      () => {
        img.src = ''
        reject(new DOMException('stopped', 'AbortError'))
      },
      { once: true },
    )
    img.src = url
  })
}

/**
 * Set the head up on a canvas. Resolves to null where it cannot run (no WebGL, a GPU whose largest
 * texture is smaller than the atlases, or a context taken away mid-load), and the still simply stays.
 * Listening for a lost context is the caller's job: it has to outlive any one attempt made here.
 *
 * @param {HTMLCanvasElement} canvas
 * @param {{rig: object, base: string, need: number, signal: AbortSignal}} options
 *   base: the folder that holds head.webp, lids.webp and flow.webp, with a trailing slash
 *   need: how many device pixels wide the head is shown
 */
export async function createFace(canvas, { rig, base, need, signal }) {
  const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false })
  if (!gl || gl.isContextLost()) return null
  // The shader addresses single pixels in an atlas thousands of pixels wide. A GPU with only medium
  // precision in its fragment shaders cannot, and would smear the face, so there the character stays a still.
  if (!gl.getShaderPrecisionFormat(gl.FRAGMENT_SHADER, gl.HIGH_FLOAT)?.precision) return null
  const limit = gl.getParameter(gl.MAX_TEXTURE_SIZE)
  const widest = Math.max(rig.nu, rig.nv)
  // the full-size poses when the head is shown large or on a dense screen, the small ones otherwise
  const small = need <= rig.small * 1.1 || limit < widest * rig.cell
  const cellPx = small ? rig.small : rig.cell
  if (limit < widest * cellPx || limit < 4 * rig.nv * 128 || limit < 2 * rig.nu * 128) return null
  const tag = small ? '-sm' : ''

  const program = gl.createProgram()
  const quad = gl.createBuffer()
  // everything made on the GPU so far, for the exits that give up part-way
  const discard = () => {
    gl.deleteBuffer(quad)
    gl.deleteProgram(program)
  }
  for (const [type, source] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
    const s = gl.createShader(type)
    gl.shaderSource(s, source)
    gl.compileShader(s)
    gl.attachShader(program, s)
    gl.deleteShader(s) // freed with the program
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    discard()
    return null
  }

  let pictures
  try {
    pictures = await Promise.all([picture(`${base}flow.webp`, signal), picture(`${base}lids${tag}.webp`, signal), picture(`${base}head${tag}.webp`, signal)])
  } catch (e) {
    discard()
    throw e
  }
  if (signal.aborted || gl.isContextLost()) {
    discard()
    return null
  }

  gl.useProgram(program)
  gl.bindBuffer(gl.ARRAY_BUFFER, quad)
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)
  const p = gl.getAttribLocation(program, 'p')
  gl.enableVertexAttribArray(p)
  gl.vertexAttribPointer(p, 2, gl.FLOAT, false, 0, 0)

  const uniform = (name) => gl.getUniformLocation(program, name)
  const textures = [['flow', false], ['lids', true], ['head', true]].map(([name, colour], unit) => {
    const t = gl.createTexture()
    gl.activeTexture(gl.TEXTURE0 + unit)
    gl.bindTexture(gl.TEXTURE_2D, t)
    // the motion fields are numbers, not colours: no colour management, no alpha
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE)
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, colour)
    const format = colour ? gl.RGBA : gl.LUMINANCE
    gl.texImage2D(gl.TEXTURE_2D, 0, format, format, gl.UNSIGNED_BYTE, pictures[unit])
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    gl.uniform1i(uniform(name), unit)
    return t
  })

  gl.uniform2f(uniform('grid'), rig.nu, rig.nv)
  gl.uniform4f(uniform('band'), ...rig.band)
  gl.uniform2f(uniform('ramp'), ...rig.ramp)
  gl.uniform1f(uniform('reach'), rig.flow)
  gl.uniform1f(uniform('texel'), 0.5 / cellPx)
  const uCell = uniform('cell')
  const uFrac = uniform('frac')
  const uLid = uniform('lid')
  gl.disable(gl.BLEND)
  gl.clearColor(0, 0, 0, 0)

  return {
    /** u: -1 looking toward picture-left .. 1 right. v: -1 up .. 1 down. lid: 0 open .. 1 closed. */
    draw(u, v, lid) {
      if (gl.isContextLost()) return
      const gx = ((Math.min(1, Math.max(-1, u)) + 1) / 2) * (rig.nu - 1)
      const gy = ((Math.min(1, Math.max(-1, v)) + 1) / 2) * (rig.nv - 1)
      const i = Math.min(Math.floor(gx), rig.nu - 2)
      const j = Math.min(Math.floor(gy), rig.nv - 2)
      gl.viewport(0, 0, canvas.width, canvas.height)
      gl.uniform2f(uCell, i, j)
      gl.uniform2f(uFrac, gx - i, gy - j)
      gl.uniform1f(uLid, lid)
      gl.clear(gl.COLOR_BUFFER_BIT)
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
    },
    /** Match the drawing buffer to the size the canvas is shown at, in device pixels. */
    resize(px) {
      const size = Math.max(64, Math.min(1024, Math.round(px)))
      if (canvas.width !== size) canvas.width = canvas.height = size
    },
    destroy() {
      textures.forEach((t) => gl.deleteTexture(t))
      discard()
    },
  }
}
