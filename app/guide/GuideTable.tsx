import styles from "./GuideTable.module.css";

interface Row {
  key: string;
  value: React.ReactNode;
}

interface GuideTableProps {
  rows: Row[];
}

// The rules inside a Guide fold-out: a table on a computer, on a phone the
// same rows one under another (name, then its text) - already inside a
// fold-out, so no second one to open.
export default function GuideTable({ rows }: GuideTableProps) {
  return (
    <>
      <table className={styles.table}>
        <thead>
          <tr>
            <th>What to Know</th>
            <th>How It Works in the Wudlands</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <td className={styles.key}>{row.key}</td>
              <td>{row.value}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <dl className={styles.list}>
        {rows.map((row) => (
          <div key={row.key} className={styles.item}>
            <dt className={styles.term}>{row.key}</dt>
            <dd className={styles.desc}>{row.value}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
