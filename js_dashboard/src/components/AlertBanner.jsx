// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\AlertBanner.jsx

export default function AlertBanner({ type, message }) {
    const colors = { success: 'bg-green-500', warning: 'bg-yellow-400', danger: 'bg-red-500', info: 'bg-blue-400' };
    return (
      <div className={`text-white p-4 rounded mb-4 ${colors[type]}`}>
        <strong>{message}</strong>
      </div>
    );
  }