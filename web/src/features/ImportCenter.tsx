import { useEffect, useMemo, useState } from "react";
import Papa from "papaparse";
import {
  AlertCircle, Download, FileUp, ShieldCheck,
  Building2, Loader2
} from "lucide-react";
import type { Branch, Principal } from "../lib/workspace";
import { can } from "../lib/workspace";
import { supabase, supabaseConfigured } from "../lib/supabase";

type CsvRow = Record<string, string>;
type ImportSummary = {
  processed?: number;
  failed?: number;
  status?: string;
  total_rows?: number;
};

const MAX_FILE_BYTES = 1024 * 1024 * 1024;
const MAX_ROWS = 1_000_000;
const MAX_INVENTORY_ROWS = 10_000;
const BATCH_SIZE = 500;

const TEMPLATE =
  "sku,barcode,name,brand,category,unit,cost_price,sale_price,stock_quantity,minimum_stock\n" +
  "SKU-001,7450000000012,Producto de ejemplo,Marca,Categoria,unidad,1.25,2.50,100,10\n";
const INVENTORY_TEMPLATE =
  "sku,stock_quantity,minimum_stock\n" +
  "SKU-001,100,10\n";

const ALIASES: Record<string, string[]> = {
  sku: ["sku", "codigo_sku", "codigo_producto"],
  barcode: ["barcode", "codigo_de_barras", "ean", "upc"],
  name: ["name", "nombre", "producto", "descripcion"],
  brand: ["brand", "marca"],
  category: ["category", "categoria"],
  unit: ["unit", "unidad"],
  cost_price: ["cost_price", "costo", "precio_costo"],
  sale_price: ["sale_price", "precio_venta", "precio"],
  stock_quantity: ["stock_quantity", "existencia", "stock", "cantidad"],
  minimum_stock: ["minimum_stock", "stock_minimo", "minimo"],
};

function normalizeHeader(value: string): string {
  return value.trim().toLocaleLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[\s-]+/g, "_");
}

function getValue(row: CsvRow, field: string): string {
  const key = Object.keys(row).find(
    candidate => ALIASES[field]?.includes(normalizeHeader(candidate))
  );
  return key ? String(row[key] ?? "").trim() : "";
}

function numberValue(value: string): number | null {
  if (!value) return null;
  const normalized = value.trim().replace(",", ".");
  const parsed = Number(normalized);
  return Number.isFinite(parsed) ? parsed : null;
}

function validateCsvFile(file: File): Promise<number> {
  return new Promise((resolve, reject) => {
    let rows = 0;
    let sourceRow = 1;
    let settled = false;

    const fail = (parser: { abort: () => void }, message: string) => {
      if (settled) return;
      settled = true;
      parser.abort();
      reject(new Error(message));
    };

    Papa.parse<CsvRow>(file, {
      header: true,
      skipEmptyLines: "greedy",
      delimiter: "",
      step: (result, parser) => {
        if (settled) return;
        sourceRow += 1;

        if (result.errors.length) {
          fail(parser, `Error de lectura en la fila ${sourceRow}: ${result.errors[0].message}`);
          return;
        }

        const row = result.data;
        const sku = getValue(row, "sku");
        const name = getValue(row, "name");
        const saleText = getValue(row, "sale_price");

        if (!sku || !name || !saleText) {
          fail(parser, `Fila ${sourceRow}: SKU, nombre y precio de venta son obligatorios.`);
          return;
        }

        const numericFields: [string, string][] = [
          ["precio de venta", saleText],
          ["precio de costo", getValue(row, "cost_price")],
          ["existencia", getValue(row, "stock_quantity")],
          ["stock mínimo", getValue(row, "minimum_stock")],
        ];

        for (const [label, value] of numericFields) {
          if (!value) continue;
          const parsed = numberValue(value);
          if (parsed === null || parsed < 0) {
            fail(parser, `Fila ${sourceRow}: ${label} debe ser un número válido y no negativo.`);
            return;
          }
        }

        rows += 1;
        if (rows > MAX_ROWS) {
          fail(parser, "El archivo supera el máximo de un millón de filas.");
        }
      },
      complete: () => {
        if (settled) return;
        settled = true;
        if (rows === 0) {
          reject(new Error("El CSV no contiene filas de datos."));
        } else {
          resolve(rows);
        }
      },
      error: error => {
        if (settled) return;
        settled = true;
        reject(new Error(error.message || "No se pudo validar el CSV."));
      },
    });
  });
}
function downloadTemplate(content = TEMPLATE, filename = "plantilla_productos_pri.csv") {
  const blob = new Blob(["\uFEFF", content], {
    type: "text/csv;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

export function ImportCenter({
  principal,
  branches,
  selectedBranchId,
}: {
  principal: Principal;
  branches: Branch[];
  selectedBranchId: number | "all";
}) {
  const [mode, setMode] = useState<"products" | "inventory">("products");
  const writableBranches = useMemo(
    () => branches.filter(branch =>
      can(principal, "imports.read", { branchId: branch.id }) &&
      can(principal, "imports.create", { branchId: branch.id }) &&
      can(principal, "inventory.update", { branchId: branch.id }) &&
      (mode === "inventory" || (
        can(principal, "products.create", { branchId: branch.id }) &&
        can(principal, "prices.create", { branchId: branch.id })
      ))
    ),
    [principal, branches, mode]
  );

  const initialBranch =
    selectedBranchId !== "all" &&
    writableBranches.some(branch => branch.id === selectedBranchId)
      ? String(selectedBranchId)
      : String(writableBranches[0]?.id ?? "");

  const [branchId, setBranchId] = useState(initialBranch);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CsvRow[]>([]);
  const [headers, setHeaders] = useState<string[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [progress, setProgress] = useState(0);
  const [processed, setProcessed] = useState(0);
  const [failed, setFailed] = useState(0);
  const [totalRows, setTotalRows] = useState(0);
  const [jobId, setJobId] = useState("");
  const [status, setStatus] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!writableBranches.some(branch => String(branch.id) === branchId)) {
      setBranchId(initialBranch);
    }
  }, [writableBranches, branchId, initialBranch]);

  function clearFile() {
    setFile(null);
    setPreview([]);
    setHeaders([]);
    setErrors([]);
    setMessage("");
    setProgress(0);
    setProcessed(0);
    setFailed(0);
    setTotalRows(0);
    setJobId("");
    setStatus("");
  }

  function changeMode(nextMode: "products" | "inventory") {
    if (busy || nextMode === mode) return;
    setMode(nextMode);
    clearFile();
  }

  function handleFile(nextFile?: File) {
    clearFile();
    if (!nextFile) return;

    if (!nextFile.name.toLowerCase().endsWith(".csv")) {
      setErrors(["Selecciona un archivo CSV UTF-8."]);
      return;
    }

    if (nextFile.size <= 0) {
      setErrors(["El archivo está vacío."]);
      return;
    }

    if (nextFile.size > MAX_FILE_BYTES) {
      setErrors(["El archivo supera el límite de 1 GB."]);
      return;
    }

    setBusy(true);
    Papa.parse<CsvRow>(nextFile, {
      header: true,
      preview: 100,
      skipEmptyLines: "greedy",
      delimiter: "",
      complete: result => {
        const fields = result.meta.fields ?? [];
        const normalized = fields.map(normalizeHeader);
        const duplicates = normalized.length !== new Set(normalized).size;
        const requiredFields = mode === "products"
          ? ["sku", "name", "sale_price"]
          : ["sku", "stock_quantity"];
        const missing = requiredFields.filter(field =>
          !normalized.some(header => ALIASES[field]?.includes(header))
        );

        setHeaders(fields);
        setPreview(result.data);
        setFile(nextFile);

        if (duplicates) {
          setErrors(["El archivo contiene encabezados duplicados."]);
        } else if (missing.length) {
          setErrors([
            `Faltan columnas obligatorias: ${missing.join(", ")}.`,
          ]);
        } else if (result.errors.length) {
          setErrors([result.errors[0].message]);
        } else if (!result.data.length) {
          setErrors(["No se encontraron filas de datos."]);
        }

        setBusy(false);
      },
      error: error => {
        setErrors([error.message || "No se pudo leer el CSV."]);
        setBusy(false);
      },
    });
  }

  async function startInventoryImport(client: NonNullable<typeof supabase>, supermarketId: number) {
    if (!file) return;
    const parsed = await new Promise<CsvRow[]>((resolve, reject) => {
      Papa.parse<CsvRow>(file, {
        header: true,
        skipEmptyLines: "greedy",
        delimiter: "",
        complete: result => result.errors.length
          ? reject(new Error(result.errors[0].message))
          : resolve(result.data),
        error: error => reject(error),
      });
    });
    if (!parsed.length) throw new Error("El CSV no contiene filas de inventario.");
    if (parsed.length > MAX_INVENTORY_ROWS) {
      throw new Error(`La importación de inventario admite hasta ${MAX_INVENTORY_ROWS.toLocaleString("es-PA")} filas por archivo.`);
    }

    setTotalRows(parsed.length);
    setMessage("Buscando productos existentes por SKU...");
    const skuRows = new Map<string, { row: CsvRow; sourceRow: number; quantity: number; minimum: number }>();
    const outcomes: Record<string, unknown>[] = [];
    const seen = new Set<string>();
    const validSkus: string[] = [];

    parsed.forEach((row, index) => {
      const sourceRow = index + 2;
      const sku = getValue(row, "sku").trim();
      const quantityText = getValue(row, "stock_quantity");
      const minimumText = getValue(row, "minimum_stock");
      const quantity = numberValue(quantityText);
      const minimum = minimumText ? numberValue(minimumText) : 0;
      const normalizedSku = sku.toLocaleUpperCase();
      let errorCode = "";

      if (!sku || quantity === null || minimum === null || quantity < 0 || minimum < 0 || quantity > 99999999999.999 || minimum > 99999999999.999 || Number(quantity.toFixed(3)) !== quantity || Number(minimum.toFixed(3)) !== minimum) {
        errorCode = "VALIDATION_ERROR";
      } else if (seen.has(normalizedSku)) {
        errorCode = "DUPLICATE_ROW";
      } else {
        seen.add(normalizedSku);
        validSkus.push(sku);
        skuRows.set(normalizedSku, { row, sourceRow, quantity, minimum });
      }
      if (errorCode) outcomes.push({ source_row_number: sourceRow, status: "rejected", error_code: errorCode });
    });

    const uniqueSkus = [...new Set(validSkus)];
    const productsBySku = new Map<string, number>();
    for (let offset = 0; offset < uniqueSkus.length; offset += 500) {
      const batch = uniqueSkus.slice(offset, offset + 500);
      const { data, error } = await client.from("products")
        .select("id,sku")
        .eq("supermarket_id", supermarketId)
        .in("sku", batch);
      if (error) throw error;
      for (const product of data ?? []) {
        if (product.sku && Number.isSafeInteger(Number(product.id))) {
          productsBySku.set(String(product.sku).toLocaleUpperCase(), Number(product.id));
        }
      }
    }

    const acceptedRows = [...skuRows.entries()].filter(([sku]) => productsBySku.has(sku));
    for (const [sku, item] of skuRows.entries()) {
      if (!productsBySku.has(sku)) outcomes.push({
        source_row_number: item.sourceRow,
        status: "rejected",
        error_code: "MISSING_PRODUCT",
      });
    }
    const { data: authData, error: authError } = await client.auth.getUser();
    if (authError || !authData.user) throw new Error("No se pudo verificar la sesión del usuario.");
    const { data: importRecord, error: insertError } = await client.from("csv_imports").insert({
      supermarket_id: supermarketId,
      uploaded_by: authData.user.id,
      file_name: file.name,
      import_type: "inventory",
      status: "processing",
    }).select("id").single();
    if (insertError) throw insertError;
    const importId = Number(importRecord.id);
    setJobId(String(importId));

    if (!acceptedRows.length) {
      if (outcomes.length) await recordInventoryOutcomes(client, outcomes, supermarketId, importId);
      await client.from("csv_imports").update({ status: "failed", rows_processed: 0, rows_failed: outcomes.length })
        .eq("id", importId).eq("supermarket_id", supermarketId);
      setFailed(outcomes.length);
      setProcessed(0);
      setProgress(100);
      setStatus("failed");
      setMessage("No se aplicaron cambios: no se encontraron filas válidas con productos existentes.");
      return;
    }

    const productIds = [...new Set(acceptedRows.map(([sku]) => productsBySku.get(sku)!).filter(Boolean))];
    const { error: baselineError } = await client.rpc("pri_capture_csv_inventory_baseline", {
      p_import_id: importId,
      p_supermarket_id: supermarketId,
      p_product_ids: productIds,
    });
    if (baselineError) throw baselineError;

    let committed = 0;
    let rejected = outcomes.length;
    let uncertain = false;
    setMessage("Aplicando ajustes de inventario y registrando movimientos...");
    for (const [sku, item] of acceptedRows) {
      const productId = productsBySku.get(sku)!;
      const { data, error } = await client.rpc("pri_import_inventory_snapshot", {
        p_import_id: importId,
        p_supermarket_id: supermarketId,
        p_product_id: productId,
        p_stock_quantity: item.quantity,
        p_minimum_stock: item.minimum,
        p_source_row_number: item.sourceRow,
      });
      if (error) {
        // A transport/RPC error can leave the commit outcome unknown. Stop; never replay automatically.
        uncertain = true;
        outcomes.push({ source_row_number: item.sourceRow, status: "unknown", error_code: "UNKNOWN_RPC_OUTCOME" });
        rejected += 1;
        setErrors([`No se pudo confirmar el resultado de la fila ${item.sourceRow}. Revisa el historial de importaciones antes de volver a cargar el archivo.`]);
        break;
      }
      const result = data as { accepted?: boolean } | null;
      if (result?.accepted) committed += 1;
      else {
        rejected += 1;
        outcomes.push({ source_row_number: item.sourceRow, status: "rejected", error_code: "WRITE_REJECTED" });
      }
      setProcessed(committed);
      setFailed(rejected);
      setProgress(Math.min(99, Math.round(((committed + rejected) / parsed.length) * 99)));
    }

    if (outcomes.length) await recordInventoryOutcomes(client, outcomes, supermarketId, importId);
    const finalStatus = uncertain ? "partial" : rejected ? (committed ? "partial" : "failed") : "completed";
    const { error: updateError } = await client.from("csv_imports").update({
      status: finalStatus,
      rows_processed: committed,
      rows_failed: rejected,
    }).eq("id", importId).eq("supermarket_id", supermarketId);
    if (updateError) throw updateError;
    setProcessed(committed);
    setFailed(rejected);
    setProgress(100);
    setStatus(finalStatus);
    if (!uncertain) setMessage("Importación de inventario finalizada. Se registraron los ajustes como movimientos trazables.");
  }

  async function recordInventoryOutcomes(
    client: NonNullable<typeof supabase>,
    outcomes: Record<string, unknown>[],
    supermarketId: number,
    _importId: number | null
  ) {
    if (!outcomes.length) return;
    for (let offset = 0; offset < outcomes.length; offset += 500) {
      const { error } = await client.rpc("pri_record_import_row_outcomes", {
        p_import_id: _importId,
        p_supermarket_id: supermarketId,
        p_outcomes: outcomes.slice(offset, offset + 500),
      });
      if (error) throw error;
    }
  }

  async function startImport() {
    if (!file || !branchId || busy || errors.length) return;

    if (!supabaseConfigured || !supabase) {
      setErrors(["PRI no tiene conexión configurada con el servidor."]);
      return;
    }

    const client = supabase;
    const supermarketId = Number(branchId);

    if (!Number.isSafeInteger(supermarketId) || supermarketId <= 0) {
      setErrors(["La sucursal seleccionada no es válida."]);
      return;
    }

    setBusy(true);
    setErrors([]);
    setMessage("Preparando importación segura...");
    setProgress(0);
    setProcessed(0);
    setFailed(0);
    setTotalRows(0);

    if (mode === "inventory") {
      try { await startInventoryImport(client, supermarketId); }
      catch (error) { setErrors([error instanceof Error ? error.message : "No se pudo completar la importación de inventario."]); }
      finally { setBusy(false); }
      return;
    }

    const storageKey =
      `pri-catalog-import:${supermarketId}:${file.name}:${file.size}:${file.lastModified}`;

    let currentJobId = "";
    let sourceRow = 1;
    let received = 0;
    let completed = 0;
    let rejected = 0;
    let buffer: Record<string, unknown>[] = [];
    let stopped = false;

    try {
      const validatedTotal = await validateCsvFile(file);
      setTotalRows(validatedTotal);
      setMessage(`Validación completa: ${validatedTotal.toLocaleString("es-PA")} filas. Procesando lotes...`);

      const saved = localStorage.getItem(storageKey);

      if (saved) {
        currentJobId = saved;
      } else {
        const { data, error } = await client.rpc(
          "pri_create_catalog_import_job",
          {
            p_supermarket_id: supermarketId,
            p_file_name: file.name,
            p_file_size_bytes: file.size,
            p_file_sha256: null,
          }
        );

        if (error) throw error;
        if (!data) throw new Error("El servidor no devolvió el identificador del trabajo.");

        currentJobId = String(data);
        localStorage.setItem(storageKey, currentJobId);
      }

      setJobId(currentJobId);
      setMessage("Procesando el archivo por lotes...");

      const sendBatch = async () => {
        if (!buffer.length) return;

        const currentBatch = buffer;
        buffer = [];

        const { data, error } = await client.rpc(
          "pri_process_catalog_import_batch",
          {
            p_job_id: currentJobId,
            p_rows: currentBatch,
          }
        );

        if (error) throw error;

        const result = data as {
          processed?: number;
          failed?: number;
          rows_processed?: number;
          rows_failed?: number;
        };

        completed = result.rows_processed ?? completed + (result.processed ?? 0);
        rejected = result.rows_failed ?? rejected + (result.failed ?? 0);

        setProcessed(completed);
        setFailed(rejected);
        setProgress(Math.min(99, Math.round(
          (received / validatedTotal) * 99
        )));
      };

      await new Promise<void>((resolve, reject) => {
        let parserFailed = false;

        Papa.parse<CsvRow>(file, {
          header: true,
          skipEmptyLines: "greedy",
          delimiter: "",
          step: (result, parser) => {
            if (parserFailed || stopped) return;

            const row = result.data;
            sourceRow += 1;

            if (result.errors.length) {
              parserFailed = true;
              parser.abort();
              reject(new Error(
                `Error de lectura cerca de la fila ${sourceRow}: ${result.errors[0].message}`
              ));
              return;
            }

            const sku = getValue(row, "sku");
            const name = getValue(row, "name");
            const priceText = getValue(row, "sale_price");
            const costText = getValue(row, "cost_price");
            const stockText = getValue(row, "stock_quantity");
            const minimumText = getValue(row, "minimum_stock");

            const payload = {
              source_row_number: sourceRow,
              sku,
              barcode: getValue(row, "barcode"),
              name,
              brand: getValue(row, "brand"),
              category: getValue(row, "category"),
              unit: getValue(row, "unit") || "unidad",
              cost_price: costText ? String(numberValue(costText) ?? costText) : null,
              sale_price: priceText ? String(numberValue(priceText) ?? priceText) : null,
              stock_quantity: stockText ? String(numberValue(stockText) ?? stockText) : "0",
              minimum_stock: minimumText ? String(numberValue(minimumText) ?? minimumText) : "0",
            };

            buffer.push(payload);
            received += 1;

            if (received > MAX_ROWS) {
              parserFailed = true;
              parser.abort();
              reject(new Error("El archivo supera el máximo de un millón de filas."));
              return;
            }

            if (buffer.length >= BATCH_SIZE) {
              parser.pause();

              void sendBatch()
                .then(() => {
                  if (!parserFailed && !stopped) parser.resume();
                })
                .catch(error => {
                  parserFailed = true;
                  parser.abort();
                  reject(error);
                });
            }
          },
          complete: () => {
            if (parserFailed || stopped) return;

            void sendBatch()
              .then(async () => {
                if (received === 0) {
                  throw new Error("El CSV no contiene filas de datos.");
                }

                const { data, error } = await client.rpc(
                  "pri_finalize_catalog_import_job",
                  {
                    p_job_id: currentJobId,
                    p_total_rows: received,
                  }
                );

                if (error) throw error;

                const summary = data as ImportSummary;
                completed = summary.processed ?? completed;
                rejected = summary.failed ?? rejected;

                setProcessed(completed);
                setFailed(rejected);
                setTotalRows(received);
                setProgress(100);
                setStatus(summary.status ?? "completed");
                setMessage("Importación finalizada.");
                localStorage.removeItem(storageKey);
                resolve();
              })
              .catch(reject);
          },
          error: error => {
            if (!parserFailed) reject(error);
          },
        });
      });
    } catch (error) {
      setErrors([
        error instanceof Error
          ? error.message
          : "No se pudo completar la importación.",
      ]);
      setMessage("El trabajo quedó guardado para intentar reanudarlo con el mismo archivo.");
    } finally {
      setBusy(false);
    }
  }

  const invalidPreview = preview.filter(row => {
    const sku = getValue(row, "sku");
    if (mode === "inventory") {
      const quantity = numberValue(getValue(row, "stock_quantity"));
      const minimumText = getValue(row, "minimum_stock");
      const minimum = minimumText ? numberValue(minimumText) : 0;
      return !sku || quantity === null || quantity < 0 || minimum === null || minimum < 0;
    }
    const name = getValue(row, "name");
    const price = numberValue(getValue(row, "sale_price"));
    return !sku || !name || price === null || price < 0;
  }).length;

  return (
    <div className="content import-page">
      <div className="welcome-row">
        <div>
          <div className="eyebrow">OPERACIONES · CENTRO DE DATOS</div>
          <h1>Importar datos</h1>
          <p>Incorpora catálogos grandes a PRI mediante procesamiento progresivo y seguro.</p>
        </div>
      </div>

      <div className="security-strip">
        <ShieldCheck size={17} />
        <span>Sesión autenticada</span>
        <b>·</b>
        <span>Validación en servidor</span>
        <b>·</b>
        <span>Permisos por sucursal</span>
      </div>

      <section className="panel import-workspace">
        <div className="import-mode-tabs" role="group" aria-label="Tipo de importación">
          <button type="button" className={mode === "products" ? "primary-btn" : "outline-btn"} onClick={() => changeMode("products")} disabled={busy}>Productos y catálogo</button>
          <button type="button" className={mode === "inventory" ? "primary-btn" : "outline-btn"} onClick={() => changeMode("inventory")} disabled={busy}>Inventario existente</button>
        </div>
        <div className="import-workspace-head">
          <div>
            <span className="import-step">{mode === "products" ? "01 · CATÁLOGO MAESTRO" : "02 · EXISTENCIAS"}</span>
            <h2>{mode === "products" ? "Importar productos" : "Actualizar inventario"}</h2>
            <p>{mode === "products" ? "Registra productos, precios e inventario inicial mediante procesamiento por lotes." : "Actualiza existencias de productos ya registrados, identificados por SKU, sin crear productos ni cambiar precios."}</p>
          </div>
        </div>

        <div className="import-branch-field">
          <label className="import-field-label" htmlFor="pri-import-branch">
            Sucursal de destino
          </label>
          <div className="import-branch-control">
            <Building2 size={18} />
            <select
              id="pri-import-branch"
              value={branchId}
              onChange={event => setBranchId(event.target.value)}
              disabled={busy}
            >
              {writableBranches.map(branch => (
                <option key={branch.id} value={branch.id}>{branch.name}</option>
              ))}
            </select>
          </div>
          <small>{mode === "products" ? "El catálogo y las existencias iniciales se registran en esta sucursal." : "Los ajustes se registran únicamente en esta sucursal y generan movimientos trazables."}</small>
        </div>

        <div
          className={`import-dropzone ${dragActive ? "drag-active" : ""}`}
          onDragOver={event => {
            event.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={event => {
            event.preventDefault();
            setDragActive(false);
            if (!busy) handleFile(event.dataTransfer.files?.[0]);
          }}
        >
          <div className="import-upload-icon"><FileUp size={24} /></div>
          <strong>
            {busy ? "Procesando archivo..." : file?.name ?? (mode === "products" ? "Arrastra tu catálogo CSV aquí" : "Arrastra tu inventario CSV aquí")}
          </strong>
          <span>{mode === "products" ? "CSV UTF-8 · Hasta 1 GB · Hasta 1.000.000 de filas" : "CSV UTF-8 · Hasta 10.000 filas · SKU, existencia y mínimo opcional"}</span>
          <label className="import-file-button" htmlFor="pri-import-file">
            {file ? "Cambiar archivo" : "Seleccionar archivo"}
          </label>
          <input
            id="pri-import-file"
            type="file"
            accept=".csv,text/csv"
            disabled={busy || !branchId}
            onChange={event => handleFile(event.target.files?.[0])}
          />
        </div>

        <div className="import-template-row">
          <p>¿Necesitas la estructura correcta para tu archivo?</p>
          <button type="button" className="outline-btn" onClick={() => downloadTemplate(mode === "products" ? TEMPLATE : INVENTORY_TEMPLATE, mode === "products" ? "plantilla_productos_pri.csv" : "plantilla_inventario_pri.csv")}>
            <Download size={16} /> Descargar plantilla
          </button>
        </div>

        {errors.map((error, index) => (
          <div className="error-banner" role="alert" key={index}>
            <AlertCircle size={16} /> {error}
          </div>
        ))}

        {file && !errors.length && (
          <div className="import-validation">
            <div className="import-summary">
              <div>
                <small>FILAS DE MUESTRA</small>
                <strong>{preview.length.toLocaleString("es-PA")}</strong>
              </div>
              <div>
                <small>CON ERRORES EN MUESTRA</small>
                <strong className={invalidPreview ? "import-bad" : "import-good"}>
                  {invalidPreview.toLocaleString("es-PA")}
                </strong>
              </div>
              <div>
                <small>OBJETIVO</small>
                <strong>{mode === "products" ? "1.000.000" : "10.000"}</strong>
              </div>
            </div>

            <p>
              {mode === "products" ? "Se muestran hasta 100 filas como vista previa. La validación completa se realiza durante el procesamiento en el servidor." : "Se muestran hasta 100 filas. Se buscarán los SKU en la sucursal; no se crearán productos nuevos."}
            </p>

            <div className="import-preview-scroll">
              <table>
                <thead>
                  <tr>
                    {headers.slice(0, 8).map(header => (
                      <th key={header}>{header}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.slice(0, 10).map((row, index) => (
                    <tr key={index}>
                      {headers.slice(0, 8).map(header => (
                        <td key={header}>{row[header] || "—"}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <button
              type="button"
              className="primary-btn"
              disabled={busy || !branchId || invalidPreview > 0}
              onClick={() => void startImport()}
            >
              {busy
                ? <><Loader2 size={16} className="spin" /> Procesando...</>
                : "Iniciar importación"}
            </button>

            {invalidPreview > 0 && (
              <p className="import-bad">
                Corrige los errores de las filas de muestra antes de continuar.
              </p>
            )}
          </div>
        )}

        {busy && (
          <div className="import-validation">
            <div className="import-validation-title">
              <h3>Importación en progreso</h3>
              <strong>{progress === 100 ? "Finalizando…" : "Procesando…"}</strong>
            </div>
            <div className="import-progress-track">
              <div
                className="import-progress-value"
                style={{ width: `${progress}%` }}
              />
            </div>
            <div className="import-summary">
              <div><small>TOTAL VALIDADO</small><strong>{totalRows.toLocaleString("es-PA")}</strong></div>
              <div><small>REGISTRADAS</small><strong className="import-good">{processed.toLocaleString("es-PA")}</strong></div>
              <div><small>RECHAZADAS</small><strong className="import-bad">{failed.toLocaleString("es-PA")}</strong></div>
            </div>
            <p>{mode === "products" ? "Los lotes se guardan en el servidor. Si se interrumpe, selecciona el mismo archivo para reanudar." : "Cada ajuste se registra en el historial de movimientos. Si se interrumpe una operación, revisa el historial antes de volver a intentarla."}</p>
          </div>
        )}

        {message && (
          <div className="notice">
            {message}
            {jobId && <small> · Trabajo: {jobId}</small>}
          </div>
        )}

        {status && (
          <div className="import-summary">
            <div><small>ESTADO FINAL</small><strong>{status}</strong></div>
            <div><small>PROCESADAS</small><strong className="import-good">{processed.toLocaleString("es-PA")}</strong></div>
            <div><small>RECHAZADAS</small><strong className="import-bad">{failed.toLocaleString("es-PA")}</strong></div>
          </div>
        )}

        {!writableBranches.length && (
          <div className="notice">
            Tu cuenta no tiene una sucursal con los permisos necesarios para esta operación.
          </div>
        )}
      </section>

      <section className="import-next-stage">
        <div>
          <span className="import-step">ALCANCE ACTUAL</span>
          <h2>{mode === "products" ? "Catálogo de productos" : "Inventario por sucursal"}</h2>
          <p>
            Esta operación registra productos nuevos, precios e inventario inicial.
            No sobrescribe silenciosamente productos existentes: los SKU y códigos
            de barras duplicados se reportan como rechazados.
          </p>
          <p>
            {mode === "products" ? "La importación de productos también registra precios e inventario inicial; no sustituye el flujo independiente de existencias." : "Este flujo solo ajusta saldos de productos existentes. Los productos desconocidos se rechazan y no se crean automáticamente."}
          </p>
        </div>
      </section>
    </div>
  );
}